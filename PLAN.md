# PLAN — What Public Data Can and Cannot Show About Gas Market Power Behind GB Constraints (`constraint-market-power-data`)

*v2.1.3, draft for review. Not frozen. Two parts: an answerability note and the pivotality study. Version history is in the decision log (§14).*

Owner: Andy Moran (Heaviside Analytics)

For: a reviewer checking the plan before its rules are frozen. It states the two questions version 1 answers, how it answers them, what has already been seen, and what waits for later.

Sister project: [`dispatch-realisation`](https://github.com/AndyMoran/dispatch-realisation). Its findings shape this plan. IDs such as M1 or R27 refer to that project's `ASSUMPTIONS.md`.

Prior work, and what this plan borrows from it, is in `LITERATURE.md`.

---

## 1. The project in two parts

**Version 1 asks what must be known before anyone can claim that gas generators, and peakers in particular, hold market power behind GB transmission constraints. It then measures how much one missing piece changes the answer.**

Picture someone who says a gas plant has a monopoly behind a constraint. To check the claim, you would need four things: which units can relieve the constraint, how much the others could really supply, how much relief was needed, and what the plant's energy cost to produce. If public data cannot supply one of them, no claim of that kind can rest on public data, however good the method.

- **Part 1, the answerability note (§3),** lists those prerequisites and grades each one: answerable, bounded or unanswerable from public data. For each gap it names who holds the missing data and what would close it. It reads no outcome data, so it is published before the freeze.
- **Part 2, the pivotality study (§§4–9),** takes one gap, the count of battery capacity, and measures how far it moves a structural measure of market power. Part 1 can say a gap exists; only Part 2 can say how much it matters.

Part 2 scores all gas portfolios, with peaker portfolios as a slice (§5.4); Part 1 uses the same distinction. Neither part finds that any company has, or has used, market power.

## 2. Lessons from `dispatch-realisation`

Each of these findings changed the plan from v1.3.

| Finding there | Consequence here |
|---|---|
| Public data cannot verify a battery's declared energy (MDO), and NESO's trial found declarations overstated | No "verified" or "physical" battery count. Batteries are counted three ways and reported as a range (§5.3) |
| NESO's skip rate divides by each unit's own declared limits, which changed with GC0166 on 25 June 2026 (M1) | Skip rates are not an outcome. Pivotality is built directly from offers and declarations |
| Units adopted GC0166 one by one, on no published schedule (I7a); adoption dates come from each unit's first non-default submission (M4a) | No system-wide start date. Adoption is dated unit by unit, and the comparison is winter with winter |
| No public data show which unit holds which reserve or response contract (R27) | Every battery count carries a contract caveat; the no-battery count brackets it |
| The lead party registered for a unit is not always its owner or operator (I4) | Portfolios are built two ways, and the gap is reported (§5.4) |
| NESO revised its skip method and reissued data during the window (R8, R14, R16a) | NESO's skip datasets are context only, never an input |
| BMRS returns the latest settlement run by default (M6); its publication lag is unconfirmed (M14) | Declarations are taken as published by gate closure, with the lag stated |
| Tests on synthetic units with known answers showed which checks worked, before any real unit was scored | The pipeline must recover pivotality planted in synthetic zones first (§7) |

## 3. Part 1: the answerability note

### 3.1 The question

**What must be known before anyone can validly claim that gas generators, and peakers in particular, hold market power behind a GB transmission constraint, and which of those things can public data establish?**

### 3.2 Grades

Each prerequisite gets one grade. The grades are defined here, before any is assigned from evidence:

- **Answerable:** a public source establishes it directly, by a stated method, for the groups in scope.
- **Bounded:** a public source gives an upper or lower limit, or a proxy whose direction of bias is known.
- **Unanswerable:** no public source establishes it or bounds it usefully.

A grade rests on source documents and Gate 0 counts only (§8), never on a flow, limit, offer or gas unit value. A grade not yet checked against its source is PROVISIONAL. Each grade records the source, the date it was checked, who holds the missing data, and what disclosure would raise the grade.

### 3.3 The matrix

Grades as of 28 November 2026. Rows that cite `dispatch-realisation` take its finding as given; this note does not re-derive it.

| # | Prerequisite | Grade | Basis | What would raise it |
|---|---|---|---|---|
| **Network** | | | | |
| 1a | When a constraint was binding | Bounded | NESO publishes day-ahead forecast flows and limits, not actual flows (§5.1) | NESO publishing actual half-hourly flows and limits by constraint |
| 1b | Which units sit on the relief side | Bounded | Hand mapping from NESO's diagrams and the TEC register (§8). NESO maps units to constraints but does not publish the mapping (skip-rate methodology v1.0, 15 Oct 2026). Its unit-level Skips Behind Constraints file names units and months but no constraint (field names, checked 30 Nov 2026) | NESO publishing its unit-to-constraint mapping |
| 1c | How strongly each unit relieves the limit | Unanswerable (PROVISIONAL) | Needs network sensitivity factors by period. None found in a search of NESO's site on 28 Nov 2026; NESO publishes a map of named boundaries and has said it has no translation table for them. To confirm with NESO | NESO publishing sensitivity factors with the mapping |
| 1d | Whether gas was needed for voltage, inertia or long runs | Bounded | NESO's Constraint Breakdown dataset gives daily costs and volumes of constraint actions by category (inertia, voltage, thermal), not by action, unit or constraint. Long-run needs are not recorded | NESO tagging each action with its category |
| **Supply** | | | | |
| 2a | Energy each battery could deliver | Unanswerable | MDO and MDB cannot be verified from public data, and NESO uses them as submitted; no state-of-energy series is published; no register records usable MWh (`dispatch-realisation`: R5a, P4a, R31) | Filling the existing energy field in public registers, keyed to BM units |
| 2b | Capacity already committed to reserve or response | Bounded | Auction results give contracted MW by auction unit, which is not a BM unit (R27). NESO knows, by BM unit, which units hold contracts, but does not publish it (R29) | NESO publishing auction results keyed to BM units |
| 2c | What interconnectors could offer | Bounded | Flows follow cross-border trading; some submit Balancing Mechanism offers (§5.3) | — (structural; a sensitivity bounds it) |
| 2d | Who controls each unit's dispatch | Bounded | Lead party is not always owner or operator (I4); ownership from company records | Publishing the optimiser or controlling party for each BM unit |
| **Requirement** | | | | |
| 3a | How much relief each constraint needed | Unanswerable; proxy only | No actual flows; no record ties an action to a constraint (§5.2) | NESO tagging each accepted action with the constraint it served |
| 3b | Why a battery was skipped | Unanswerable | NESO's skip datasets record each skip's stage, not its reason (`dispatch-realisation` `DATA_SOURCES.md`) | NESO publishing a reason for each skip |
| **Cost and conduct** | | | | |
| 4a | Each gas unit's marginal and opportunity cost | Unanswerable at unit level (PROVISIONAL) | No public heat rates, start costs or minimum-run costs by unit found; generic benchmarks only | Held by owners. Ofgem can request information from generation licensees (standard condition 13), from market participants under REMIT, and under its concurrent Competition Act powers |
| 4b | Structure versus conduct | Structure answerable, conditional on rows 1–3; conduct unanswerable | Part 2 measures structure. Conduct needs row 4a and evidence of intent. No constraint-specific licence condition covers import-side offers (§10) | Row 4a, held by Ofgem in an investigation |

### 3.4 Evidence and timing

Gate 0 (§8) supplies two of the grades as numbers: the share of registered MW the hand mapping assigns to a side (row 1b), and the share of near-limit periods with complete records. Both are counts, not values. Part 1 is written after Gate 0 and published before the freeze, so nothing in it can depend on outcome data.

### 3.5 Output

A working note of about 3,000 words: the matrix, its evidence, and a short list of the disclosures that would raise each unanswerable or bounded row, addressed to the body that holds the data. It makes no claim about any portfolio or unit.

The event audit's worked examples (§5.7) follow as an addendum, so that the note is not held for them.

## 4. Part 2: the pivotality question

Part 2 takes row 2a of the matrix (§3.3), the energy batteries could deliver, and measures how much it changes a structural measure of market power. Its answer is conditional on the bounded rows 1a, 1b, 2b, 2c and 2d, and on the proxy for row 3a.

**When NESO forecast a constraint to be near its limit and accepted actions to relieve it, how often was one gas portfolio's offered energy needed to cover those actions? And how much does the answer depend on how batteries are counted?**

A **constraint** is a limit on how much power can flow across a boundary in the transmission network. When flow nears the limit, NESO pays units on one side to raise output, or cut demand, to relieve it. A **portfolio** is the set of units controlled by one company.

A portfolio is **pivotal** when the rest of the zone cannot cover those actions without it. A pivotal company can name its price, however many rivals it has. Batteries could remove that leverage, but only if they are counted, and public data allow three ways to count them, none verified (§5.3). Version 1 reports the pivotal share under each. The gap between the three counts shows how much the answer depends on counting. It does not show that batteries would have removed pivotality.

The wording is narrow because public data are narrow:

- NESO publishes a day-ahead *forecast* of each constraint's flow, not whether it bound on the day (§5.1). Version 1 therefore measures **near-limit periods**.
- NESO flags actions on the side of a boundary that would relieve it, but not which constraint each action served (§5.2). Version 1 therefore measures **relief-side actions**.

Every finding is conditional on both.

**Why it matters.** Suppose gas pivotality behind constraints turns on battery availability that no one outside NESO can check. Then any claim about local market power, from any side, rests on the data gap that `dispatch-realisation` documents. Suppose instead pivotality is high however batteries are counted. Then batteries are not the lever. Either answer is useful.

**What version 1 does not claim.** It tests structural pivotality: whether a constraint group has enough offered energy outside one portfolio. It does not study prices, markups, rents, welfare or gas costs. It does not say why NESO skipped a battery, rank sites, or find that any company exercised market power. It reports how often a structural condition held, and how much that depends on a data gap.

## 5. Part 2: definitions

Each definition is fixed in `config/preregistration.yaml` before the gate it governs. After that it changes only through a logged deviation.

### 5.1 Constraint groups and near-limit periods

Constraint groups come from NESO's **Day Ahead Constraint Flows and Limits** dataset. It gives one forecast flow and one limit per group for each half-hour, made the day before. NESO's network diagrams draw each group's boundary and its positive flow direction.

- **Constraint group:** the units on the side of the boundary that must raise output, or cut demand, when the boundary is near its limit. This is the **relief side**.
- **Primary group: SEIMPPR23,** an import constraint around London and the South East, as drawn on NESO's October 2026 England and Wales diagram. Its relief side lies inside the boundary. The code runs from 21 April 2024 to date, so it covers both winters (§6) under one definition. Three related codes are excluded: SEIMPPR21 (13–22 June 2024) and SEIMPPR33 (13 August 2025), which were one-offs, and SEIMP, which ended on 20 April 2024. The code and its dates were checked on 28 November 2026. Its boundary, relief side and sign convention stay PROVISIONAL until Gate 0.
- **Negative control: FLOWSTH,** a north–south boundary across England. Its relief side is most of southern England and Wales, so one gas portfolio should almost never be pivotal there. It tests that the pipeline does not find pivotality where none should exist. If FLOWSTH shows a pivotal share above 1% under V0, the pipeline is checked before any other result is reported.
- **Other groups** in the dataset are export constraints, whose relief side is the rest of the country, or did not exist in the baseline winter. They are not scored.
- **Direction.** Each group is scored in one direction: the one in which its relief side must raise output. At Gate 0, the dataset's sign convention for each group is recorded from the diagram's arrows, with one example period, before any period is classified.
- **Near-limit period:** a half-hour in which the group's forecast flow, in its scoring direction, is at least 98% of its forecast limit. This is not evidence that the constraint bound on the day; NESO calls the data a day-ahead snapshot that does not track later changes. Because the forecast is fixed before dispatch, NESO's actions on the day cannot change it. NESO publishes no actual half-hourly flows, and no public record ties an action to a named constraint. If such evidence appears before the freeze, it replaces this definition through a logged change. From 22 April 2024 the forecast leaves out NESO's expected relief actions; every period in every window falls after that date.
- **Missing rows:** a half-hour with no row for the group is missing data, not a half-hour below the limit. It is excluded from every denominator and counted with its reason. On 13–22 June 2024, SEIMPPR23 has no rows on exactly the days its variant SEIMPPR21 ran, so a missing row can mean that another code covered the day. If NESO states that it publishes a group only on days it expects the group to be active, a logged change before the freeze may revise this rule.
- **Time field:** `Date_ Time GMT_BST` is UK local time. SEIMPPR23's rows per day, counted on 30 November 2026, give 46 on the spring clock changes of 2025 and 2026 and 50 on the autumn change of 2025, as local time requires. Two rules follow:
  - **The repeated autumn hour is excluded.** Its local times occur twice, and nothing in the timestamp says which copy is summer time. Both copies are excluded and counted, unless NESO documents the order. On 27 October 2024 the repeated hour is missing altogether (48 rows of 50); those half-hours are missing data.
  - **Duplicated half-hours are excluded.** A half-hour with more than one row, other than the repeated autumn hour, is excluded and counted; no copy is chosen, because choosing would mean reading values. 12 August 2025 and 19 August 2026 have every half-hour twice (96 rows). Neither lies in a scored window; 19 August 2026 is in the exploratory window.

If SEIMPPR23 fails Gate 0, version 1 reports FLOWSTH alone and says that the question it was built for could not be tested.

### 5.2 Relief-side actions

**Relief-side actions, R,** are the energy NESO accepted on a group's relief side in a half-hour, in MWh. They are the size of accepted actions that NESO flagged as system actions and that would push flow against the scoring direction. For SEIMPPR23 and FLOWSTH, these are offers: more output or less demand on the relief side.

R stands in for the amount of relief needed, which NESO does not publish. It is an imperfect stand-in, for three reasons:

- The system-action flag does not name a constraint, and system actions have other causes.
- R is partly the result of the dispatch choices under study. Scaling it by 0.8 and 1.2, as a sensitivity, does not remove that.
- Actions in the opposite direction in the same group and half-hour are not subtracted. The share of near-limit periods that contain them is reported.

Every conclusion is stated as conditional on R.

**R must be at least 1 MWh.** R is the denominator of the pivotality index (§5.5), so near-limit periods in which NESO accepted almost nothing are excluded. The rule is the same in every view. The number and share excluded are reported for each group. The metric therefore describes periods in which NESO acted, and says so.

### 5.3 Offered energy, three ways

For each unit and near-limit period, version 1 measures the energy the unit offered over the half-hour, in MWh. Four BMRS data series supply it:

- **PN,** the physical notification: the output a unit plans, set before dispatch.
- **BOD,** bid-offer data: the prices and levels at which a unit will move away from its PN. Version 1 uses the final submission for the half-hour, fixed at gate closure, one hour before it starts.
- **MEL,** maximum export limit: the most power a unit can deliver, in MW.
- **MDO,** maximum delivery offer: the energy a battery declares it can deliver, in MWh (M17). Version 1 uses the latest record published at or before gate closure that covers the start of the half-hour.

A unit's **offer headroom** is the extra energy it offered above its PN. Formally, it is the integral over the half-hour of max(0, min(highest offered level, MEL) − PN), in MWh, with BOD, MEL and PN interpolated linearly between their published points. MEL enters only inside that integral, so no expression mixes MW and MWh.

**Every unit must offer to count, batteries included.** A unit counts in a half-hour only if its BOD contains an offer above its PN. A battery that offered nothing counts as zero in every view, as a gas unit would. Counting battery capability without an offer is a labelled sensitivity only.

| View | Gas and other non-storage units | Batteries | What it represents |
|---|---|---|---|
| **V0: no batteries** | Offer headroom | Zero | Thermal offers only; the most pivotality |
| **V1: declared** | Offer headroom | The smaller of offer headroom and MDO | Battery offers limited by declared energy; unverified, possibly overstated |
| **V2: power only** | Offer headroom | Offer headroom | Battery offers with no energy limit, as before GC0166; the least pivotality |

Market monitors routinely report a residual supply index under several definitions of supply (CAISO, *Analysis of Structural System-Level Market Power*, 2019). The three views follow that practice.

V1 lies between V0 and V2 by construction. The main finding is where it lies: near V0, meaning batteries rarely remove pivotality, or near V2. Two labelled sensitivities go with it:

- V1 with every declaration cut by 25%. The figure is illustrative, not an estimate.
- V1 and V2 without the offer rule for batteries, which counts capability rather than offers.

**Interconnectors** count as zero in every view. Their flows follow cross-border trading and NESO's trades with neighbouring system operators, not Balancing Mechanism offers. Sensitivity: interconnectors at their offered volume, where they submit one. Gate 0 lists the interconnectors on each group's relief side; the diagram places several inside SEIMPPR23's boundary.

No view adjusts for unseen reserve or response contracts. Those contracts would make batteries look more available than they are, so V1 and V2 lean towards less pivotality. V0 is unaffected.

### 5.4 Portfolios

- **Primary:** units grouped by their BMRS lead party.
- **Sensitivity:** units grouped by parent company, where press releases, annual reports or Companies House show ownership. The evidence is recorded and graded as in I4.
- **Secondary units,** registered by third parties, form their own portfolio in both.
- **Portfolios span technologies.** A portfolio holds all its units on the relief side, of every kind. Its batteries count in its own offered energy, never in its rivals'. A battery owned with a gas plant does not discipline it (Andrés-Cerezo and Fabra, 2023). Under V0 those batteries count as zero, as all batteries do.

**Gas portfolio:** a portfolio with registered gas capacity on the relief side. The test is what it owns, not what it offers. A gas portfolio that offers nothing in a half-hour has an offered energy of zero then.

**Peaking gas.** Each gas unit is tagged as a peaker or not:

- **peaker:** open-cycle gas turbine or gas reciprocating engine;
- **not a peaker:** combined-cycle gas turbine.

Gate 0 fixes the tagging rule from BMRS fuel type and plant records, never from output in either window. Whether BMRS separates gas engines from other fuel types is PROVISIONAL. A **peaker portfolio** is a gas portfolio whose gas capacity in the group is all peaking plant. Mixed portfolios count only in the all-gas metric.

### 5.5 Pivotality

The **residual supply index (RSI)** asks whether everyone else could cover the need without one portfolio. For gas portfolio g in group c, half-hour t and view v:

> RSI_{g,c,t}^v = (Σ_{m≠g} Q_{m,c,t}^v) ÷ R_{c,t}

Here Q is a portfolio's offered energy under that view. Portfolio g is **pivotal** when RSI < 1 and g itself offers some energy (Q_{g,c,t}^v > 0). A portfolio that offers nothing cannot be pivotal.

**Shortfall periods.** Sometimes every unit's offered energy together falls short of R. Then no single portfolio is pivotal in any useful sense. This can happen under V0, because R includes relief that batteries or interconnectors actually provided. Shortfall periods are counted and reported separately for each view. Offered energy only rises from V0 to V1 to V2, so any shortfall period under V1 or V2 is also one under V0.

**Common base.** All three views are compared on one set of periods: every near-limit period with R of at least 1 MWh that is not a shortfall period under V0. Such a period is a shortfall period under no view.

**Primary metric:** the share of the common base in which at least one gas portfolio is pivotal, under each view. Reported with it:

- each view's share over its own non-shortfall periods;
- a table counting near-limit periods, periods excluded for low R, and shortfall periods by view.

**Secondary metric:** the share of the common base that is pivotal under V0 but not under V1.

**Jointly pivotal sensitivity.** This follows PJM's Three Pivotal Supplier test. It reports the share of the common base in which the two, and then the three, gas portfolios offering the most energy in that half-hour are pivotal together. That is, all other units' offered energy falls short of R, and each of the two or three offers some energy. It is reported under each view.

**Peaker slice:** both metrics again, with g limited to peaker portfolios.

**Intervals** are 95%, from a block bootstrap by day. They cover variation across days only. They take as given the assignment of units to sides, the portfolio mapping, R and the definitions above. The sensitivities carry those other uncertainties, and every interval says so.

### 5.6 Adoption

A battery counts under V1 only from its own adoption date: its first non-default MDO or MDB submission (M4a). Before that date, its V1 energy is MEL × 0.5 h. Under the old 30-minute rule, MEL was the power a unit declared it could hold for 30 minutes (R25).

### 5.7 Event audit, and its method-development window

**The event audit takes each half-hour in which NESO accepted a gas peaker's offer while a battery on the same relief side offered and was not accepted. It asks which explanations public data can rule out.** It turns each grade in the matrix (§3.3) into a count over real events. It describes; it does not find the reason for any decision, and NESO's reasons are not public (row 3b).

**Event.** A half-hour *t* in a near-limit period (§5.1) of SEIMPPR23 in which:

- a peaker *p* (§5.4) on the relief side has an accepted offer (BOALF) covering *t*; and
- a battery *b* on the relief side has, in its BOD fixed at gate closure for *t*, an offer above its PN, and no acceptance covering *t*.

This is the project's own definition of a battery passed over, not NESO's skip measure. Where NESO's in-merit files cover the window (in the method window, from 1 December 2024), NESO's measure is reported beside it as a cross-check, never in its place. Each pair (*t*, *p*, *b*) is one event.

**Tests.** Each explanation gets one of three results for each event: *ruled out*, *not ruled out*, or *cannot be tested*. The tests below are drafts. They are fixed, with every threshold, before any value in the method-development window is read (step 4 below), and changed afterwards only by a logged decision before the freeze.

| # | Explanation | Test (draft) | Expected result |
|---|---|---|---|
| E1 | Price | Ruled out if *b*'s lowest offer price above PN, in BOD at gate closure for *t*, is below the price of *p*'s accepted offer for *t* | Can rule out |
| E2 | The peaker was already committed | Not ruled out if *p*'s acceptance covering *t* continues one that started earlier and *t* falls within *p*'s minimum non-zero time (MNZT) from that start, or if *p*'s notice to deviate from zero (NDZ) meant NESO had to instruct it before *t*'s gate closure; otherwise ruled out | Can rule out. Gas dynamic data show why gas was called early or kept on, not that its limits forced the choice |
| E3 | Battery power | Ruled out if *b*'s offer headroom in *t* (§5.3) is at least *p*'s accepted energy in *t* | Can rule out |
| E4 | Battery duration | Ruled out if *b*'s declared energy covers *p*'s accepted energy over *p*'s whole acceptance. Declared energy is MEL × 0.5 h in the method window, under the 30-minute rule, and MDO at gate closure in the confirmatory window | Bounded: declared, not verified (row 2a). Two tests, one per window |
| E5 | Contract commitments | Testable only where an auction unit maps cleanly to *b*; R27 found no such unit-week | Cannot be tested, in practice |
| E6 | Location | *b* and *p* are on the same side by construction. Equal effect on the limit cannot be tested (row 1c) | Cannot be tested |
| E7 | Voltage or inertia | No per-event test. The event is marked if NESO's Constraint Breakdown shows voltage or inertia actions that day | Cannot be tested; day marked as context (row 1d) |
| E8 | NESO's reason | None | Cannot be tested (row 3b) |

**Reported:** for each explanation, the number of events in each result; and the number of events in which every testable explanation (E1–E4) is ruled out. Those are the events public data cannot explain. Counts follow the disclosure rules (§10).

**Method-development window: winter 2024–25.** The method is built and tested on 6 November 2024 to 31 March 2025, behind SEIMPPR23, a window no part of Part 2 uses. It involves the same constraint, mostly the same plants and the same companies as Part 2. So it can teach about Part 2's units, not only its data, and the order below keeps it from shaping Part 2's choices:

1. **Metadata checks.** Whether NESO's in-merit files cover the window, by listing the dataset's files (`cmpd.probe files`). Whether BMRS serves BOD for it, from Elexon's documentation: BMRS has no request that returns BOD without its values.
2. **Gate 0, counts only** (§8).
3. **Part 2's definitions committed.** §5.1–5.6 and Gate 0's mapping rules are written into `config/preregistration.yaml` and committed. The commit is named in the decision log.
4. **Tests fixed.** The event definition and tests E1–E8 are fixed, with every threshold, and committed.
5. **First prediction.** The expected count of events in each result, for the method window, is written down and committed.
6. **Window opened.** `method_development.enabled` is set to true by a logged decision. The access module then allows value reads inside that window only, and refuses to start if it overlaps any plan window (`PIPELINE_RULES.md` §16).
7. **Worked examples.** The method runs on the window. What it teaches may change the event audit's method, by a logged decision before the freeze. It never changes §5.1–5.6 or Gate 0's mapping rules.
8. **Second prediction, and freeze.** The expected counts for the confirmatory window are written down, saying what the method window taught. Both are frozen with the rest (§8).
9. **One run** in the scoring run.

**Comparing the windows.** Counts from the two windows are reported side by side, as description. Between them came GC0166, fleet growth and new service terms (§9), so a difference is not attributed to any of them. E4 uses a different test in each window and is not compared directly.

## 6. Windows, and what has been seen

| Window | Dates | Role |
|---|---|---|
| Baseline | 6 Nov 2025 – 31 Mar 2026 | Comparison, winter with winter |
| Partly seen | 25 Jun – 5 Nov 2026 | Exploratory only |
| Confirmatory | 6 Nov 2026 – 31 Mar 2027 | Primary |
| Method development | 6 Nov 2024 – 31 Mar 2025 | Event-audit method only (§5.7); never used by Part 2 |

**Seen before the freeze, through `dispatch-realisation`:**

- all MDO and MDB declarations, 25 June – 16 November 2026;
- PN and accepted actions (BOALF) for the battery fleet, 30 October – 16 November 2026, pulled and counted but not analysed;
- BMRS reference data;
- NESO auction results by unit;
- Modo Energy's November 2026 note on dispatch counts and hold lengths.

**Seen for this project, on 28 November 2026:**

- the 32 group codes in NESO's Day Ahead Constraint Flows and Limits dataset, with each code's first and last timestamp and row count, read by query without requesting any flow or limit;
- NESO's October 2026 England and Wales network diagram.

**Seen for this project, on 30 November 2026:** NESO's skip-rate dataset's file list; the field names of its two Skips Behind Constraints files; and SEIMPPR23's rows per day from 21 April 2024 to 28 November 2026. The day counts show which days in every window, the confirmatory one included, have rows. No flow, limit or skip volume was read.

**Not seen:** any flow or limit value, any unit's BOD, any gas unit's data, and any data after 16 November 2026 beyond the day counts above. The confirmatory window is frozen before any of its data are pulled.

SEIMPPR23 and FLOWSTH were chosen from the code list, the date ranges and the diagram. That was design work, done before the freeze and recorded here. Gate 0 fixes the substation list, sign conventions and mapping rules before any flow, limit, BOD or gas unit value is read.

The confirmatory window is one winter. Comparing it with the previous winter controls for season, but not for other changes between the two (§9).

## 7. Known-answer tests

Before scoring any real group, the pipeline runs on synthetic groups whose answer is known.

| Synthetic group | Planted answer | Pass band |
|---|---|---|
| Thermal units only, one dominant portfolio | Pivotal in a set share of periods | Share recovered within ±2 percentage points in all 100 runs |
| As above, plus batteries that cover the shortfall | Pivotal under V0, not under V1 or V2 | Secondary metric within ±2 points |
| Batteries that overstate MDO by 25% | V1 understates pivotality by a known amount | Bias recovered within ±2 points |
| R wrong by ±20% | Known shift in pivotal share | Sensitivity recovers the shift |
| Two units of one parent under different lead parties | Known portfolio effect | Parent sensitivity recovers it; the lead-party result shows the expected bias |
| Near-limit periods with no accepted relief | R = 0 in a known share of periods | All excluded, and the share reported exactly |
| A battery with large MDO but no offer | Counts as zero under the offer rule | Adds nothing in any view |
| A large group with many portfolios, like FLOWSTH | No portfolio pivotal by construction | Pivotal share exactly 0 in all runs (real FLOWSTH data use the 1% rule in §5.1) |
| A gas portfolio offering nothing while others fall short | Not pivotal; the period is a shortfall | Classified exactly |
| Three portfolios, none pivotal alone, two pivotal together in a set share | Known jointly pivotal share | Single-portfolio share exactly 0; two-portfolio share within ±2 points |
| A parent owning a gas plant and a battery in the group | The battery counts in the parent's own offered energy | Removing the parent removes its battery too; pivotality matches the planted value |
| Synthetic events with planted explanations: a cheaper battery offer, a peaker inside its MNZT, too little battery headroom, too little declared energy | Each event's result for E1–E4 known | Every planted result recovered exactly (§5.7) |

Settings and seeds are committed before the first run. A missed band stops real scoring until a logged deviation fixes the cause, not the count.

## 8. Gates

1. **Gate 0, data feasibility.** Confirm each of these:
   - **Groups:** the reading of SEIMPPR23 and FLOWSTH, and each one's sign convention from the diagram's arrows, with one example period.
   - **Substation list:** every transmission substation near each boundary, assigned to a side from NESO's diagram, fixed and committed before any unit is mapped.
   - **Unit assignment:** transmission-connected units by their connection site in the TEC register. Distribution-connected units, secondary units included, by grid supply point where it can be found; otherwise by grid supply point group, but only where the whole group lies on one side. At least 95% of each group's registered MW must be assigned; the rest are listed.
   - **NESO's mapping:** if NESO shares its own unit-to-group mapping, the hand mapping is compared with it and every difference reported.
   - **Coverage:** over the baseline winter, at least 95% of near-limit periods must have complete records. A complete record has the forecast flow and limit; BOALF, BOD, PN and MEL for every assigned unit; and MDO for every adopted battery. The rest are listed, never filled. Only counts are read, no values. The confirmatory window is checked the same way, to the same threshold, at the scoring run.
   - **Unassigned capacity:** at most 5% of each group's registered MW. The scoring run reports a sensitivity with every unassigned unit placed first on the relief side and then off it.
   - **Peaker tags:** the tagging rule (§5.4).

   If SEIMPPR23 fails, version 1 stops at FLOWSTH and reports why. If FLOWSTH fails, version 1 stops.
2. **Part 1 published.** The answerability note (§3), with Gate 0's counts, before the freeze.
3. **Event-audit method** (§5.7, steps 3–8): Part 2's definitions committed, tests fixed, first prediction written, window opened by a logged decision, worked examples run, second prediction written. The worked examples are published as Part 1's addendum.
4. **Gate 1, known answers.** Every band in §7 passes.
5. **Freeze.** `config/preregistration.yaml` is locked and tagged, with a Zenodo DOI, before any confirmatory data are pulled.
6. **One scoring run,** after the confirmatory window closes on 31 March 2027, including the event audit.

## 9. Confounders, and how each is handled

The matrix (§3.3) grades what public data can establish; this table says how Part 2 handles each resulting weakness.

| Confounder | Effect | Handling |
|---|---|---|
| Battery declarations unverified | V1 could lie anywhere between the true value and V2 | Three views and a 25% cut sensitivity; no "physical" view claimed |
| Unseen reserve and response contracts | Batteries look more available than they are | Stated; V0 is unaffected |
| Location within the group | Units in a group do not all relieve the boundary equally | Only boundaries whose sides can be assigned cleanly (Gate 0); stated as a limit |
| R reflects the dispatch under study, and is not tied to a named constraint | Accepted volume may serve other needs | ±20% sensitivity; conclusions stated as conditional on R; question worded as relief-side actions in near-limit periods |
| Batteries and gas counted differently | Declared capability could appear to remove pivotality without any offer | Offer rule for every unit; capability-only views as sensitivities |
| PN chosen before dispatch | Offer headroom starts from PN, which units set beforehand and may set expecting to be redispatched (Hirth and Schlecht, inc-dec gaming). It measures what units chose to offer, not what they could provide | Stated with every result; the metric is called offered energy, not capability |
| Gas needed for reasons other than energy, such as voltage or inertia | Pivotality unrelated to energy competition | Periods NESO flags for those reasons excluded where identifiable; otherwise stated |
| Season | Constraints, wind and gas prices vary through the year | Winter compared with winter |
| Changes between the two winters | Fleet growth; changes to NESO's control-room platform; Slow Reserve (from 31 March 2026); new Static FFR terms (from 31 July 2026); regulatory pressure on NESO over skips | Listed with dates; version 1 attributes no effect to GC0166 |
| Providers chose when to adopt | Early adopters may differ from the rest | Dated unit by unit; adopters not compared with non-adopters |
| Lead party is not parent | Portfolios mismeasured | Parent sensitivity; gap reported |
| Neighbouring days alike | Intervals too narrow | Block bootstrap by day; intervals labelled as conditional on mapping and R |

## 10. Disclosure

These rules apply to both parts. Part 1 makes no claim about any portfolio or unit, so only the licence paragraph below bears on it.

A finding of pivotality is close to a finding about a company's market power. A portfolio-level result could be read as an allegation under general competition law, whatever the licence position. So:

- **Public:** results by group and view, never by named portfolio. No result is published if it would identify a portfolio:
  - a group result needs at least three gas portfolios;
  - the peaker slice needs at least three peaker portfolios, whatever the group's count of gas portfolios;
  - a jointly pivotal result for k portfolios needs at least k + 2 gas portfolios, so that no result describes all of a group's gas portfolios at once;
  - an event-audit count (§5.7) needs events involving at least three peaker portfolios and at least three battery lead parties.
- **Private:** none. Unlike `dispatch-realisation`, version 1 has no per-company result to share with anyone.
- **Named results:** not in version 1. A later version would need legal review and a right of reply first.

**The licence position, as context.** Two Ofgem licence conditions bear on constraint pricing, and neither covers this case:

- The Transmission Constraint Licence Condition (SLC 20A) covers bids to reduce output in constraint periods. Ofgem's guidance of 10 June 2024 does not apply it to offers.
- The Inflexible Offers Licence Condition (SLC 20B) covers offers, but only from units with long minimum zero times, and is not tied to constraints.

So no constraint-specific condition covers offers on the import side, where SEIMPPR23 sits. The write-up may say so in one sentence, as context and not as a finding. This reading comes from Ofgem's published guidance and decisions; it is not legal advice.

## 11. Deferred and cut

| Item | Status | What would bring it back |
|---|---|---|
| H2: GC0166 narrows skip rates and markups | Deferred | A skip measure whose denominator does not move with declarations (M1), and a design that separates GC0166 from other changes at the same time |
| H3: congestion rents versus market-power rents | Deferred | A defensible dispatch counterfactual, which `dispatch-realisation` judged its weakest link |
| H4: shorter holds | Deferred | Modo Energy has already reported it; a replication would need a fixed definition of a hold |
| Markups over gas short-run marginal cost | Deferred | Unit heat rates and start costs, or bounds on them |
| HHI, a concentration index | Deferred | RSI answers the question directly; HHI would add a second measure that depends on portfolio definitions |
| Permutation tests | Deferred | Needed only for causal claims, and would need block permutation |
| Gas-network coupling (linepack, pressure) | Deferred | Separate data and expertise |
| Track 2, a commercial siting screener | Cut | It would feed back on the market it measures and lead to a service business (`dispatch-realisation` PROJECT.md §8). Revisit only with a new, logged reason |

## 12. Sources, to check at Gate 0

| Source | Use | Status |
|---|---|---|
| BMRS: BOD, BOALF with system-action flag, MEL, PN, MDO and MDB, reference data | Offers, acceptances, declarations, units | Checked in `dispatch-realisation`, except BOD and use of the system-action flag |
| NESO Day Ahead Constraint Flows and Limits (time field in UK local time, §5.1) | Near-limit periods | Half-hourly day-ahead forecasts of flow and limit for about ten groups at a time; three past years and the current one online. SEIMPPR23 and FLOWSTH cover both windows (codes and dates checked 28 Nov 2026) |
| NESO network diagrams, England and Wales (Oct 2026) and Scotland | Boundary paths and positive flow direction | Read for the code list; the sides of substations near each boundary to be fixed at Gate 0 |
| NESO constraint-level skip-rate methodology v1.0 (15 Oct 2026) | Shows NESO maps units to constraints from its Balancing Mechanism constraint definitions | Mapping not published; requested from NESO |
| Grid supply point and location of each unit | Side of boundary | PROVISIONAL: rule fixed at Gate 0 |
| NESO boundary definitions (Electricity Ten Year Statement) and TEC register connection sites | Side of smaller boundaries | PROVISIONAL: confirm they allow units to be assigned |
| BMRS fuel type and plant records | Peaker tag | PROVISIONAL: confirm open-cycle turbines and gas engines can be told apart |
| Company ownership evidence | Parent sensitivity | To be graded, as in I4 |
| NESO Constraint Breakdown (daily, by category) | Matrix row 1d; context for Part 2's non-energy confounder | Checked 28 Nov 2026 |
| NESO in-merit files for winter 2024–25 | Cross-check for the event audit's own definition (§5.7) | Checked 30 Nov 2026 by listing the dataset's files: monthly files from December 2024, none for November 2024, so the cross-check covers 1 December 2024 to 31 March 2025. Files up to October 2025 were replaced on 18 November 2025 (`dispatch-realisation` R8); the version read is recorded |
| NESO, Skips Behind Constraints, unit-level and constraint-level files (published 17 Sept 2026) | Row 1b's basis; context for the event audit | Field names checked 30 Nov 2026. Unit-level: unit, fuel type, month, bid or offer, volumes; no constraint. Constraint-level: constraint and month, with volumes. Both monthly, so neither can cross-check a half-hour. Names and months read 30 Nov 2026 (`cmpd.probe skip-constraints`): December 2024 to August 2026, so the method and baseline windows but not yet the confirmatory one. SEIMPPR23 and FLOWSTH match the forecast dataset's codes; four differ only by separator (GM+SNOW5A, SSE+GRMO, SSE-SP2, SSEN-S for GM_SNOW5A, SSE_GRMO, SSE_SP2, SSEN_S). An explicit name table is fixed at Gate 0, never fuzzy matching (`PIPELINE_RULES.md` §9). An OTHER bucket holds skips NESO assigns to no named constraint |
| BMRS BOD, BOALF, PN and MEL for winter 2024–25 | Event audit, method window | PROVISIONAL: availability from Elexon's documentation, not by querying |
| BMRS dynamic data (SEL, NDZ, MZT, MNZT and others) and run rates | Event-audit test E2 | Public through Elexon's API; history to check |
| NESO skip-rate datasets | Context only | Published at 30-minute, not 5-minute, resolution |
| Ofgem's end-of-scheme assessment of NESO's BP3 performance (2 Sept 2026) | Context only | Covers April 2025 – March 2026, before GC0166 |
| Ofgem TCLC guidance (10 June 2024) and IOLC decision (31 Aug 2023) | Licence context (§10) | Checked 28 Nov 2026 |
| `dispatch-realisation` `DATA_SOURCES.md` and `ASSUMPTIONS.md` (R5a, P4a, R27, I4) | Matrix rows 2a, 2b and 2d | Checked there; cited, not re-derived |
| `LITERATURE.md` | Prior work | Checked 28 Nov 2026; unchecked entries marked PROVISIONAL |

## 13. Timeline

| When | Step |
|---|---|
| Dec 2026 – Jan 2027 | After `dispatch-realisation` publishes: metadata checks; Gate 0; definitions written into `config/preregistration.yaml` and committed |
| Feb 2027 | Part 1 written from Gate 0 and published. Event-audit tests fixed; first prediction; method window opened; worked examples. Synthetic groups and known-answer tests; Gate 1 |
| Mar 2027 | Part 1 addendum: the worked examples. Second prediction |
| Before any confirmatory pull | Freeze, tag and DOI |
| Apr 2027 | Pull confirmatory and baseline data; one scoring run |
| May 2027 | Write-up |

## 14. Decision log

| Date | Decision | Reason |
|---|---|---|
| 2026-11-28 | v1.3 narrowed to one descriptive question: gas pivotality in binding constraints under three ways of counting batteries | Red-team review. v1.3's main metrics relied on unverifiable battery headroom; a skip-rate denominator that moves at the treatment date (M1); a system-wide start date that does not exist (I7a); and a 5-minute NESO dataset that is not published |
| 2026-11-28 | Track 2 cut. H2, H3, H4, markups, HHI and permutation tests deferred, each with what would bring it back | Each needs identification or data that version 1 lacks. Cutting Track 2 repeats a decision made in `dispatch-realisation` |
| 2026-11-28 | Confirmatory window 6 Nov 2026 – 31 Mar 2027, compared with the previous winter; 25 Jun – 5 Nov 2026 exploratory | The earlier window has been partly seen and reported on |
| 2026-11-28 | v1.5, after review. Each boundary scored in one stated direction, with the data's sign convention recorded at Gate 0 (B6 southbound, group south of it). Binding periods with R below 1 MWh excluded and counted. Peaker portfolios reported as a slice. §1 states that version 1 tests structural pivotality, not prices or costs. Added after checking the review: B6 becomes a negative control, and at least one small import-constrained boundary is sought at Gate 0 by a rule on registered capacity | Review points checked against the plan and adopted. The B6 point exposed that v1.4's default boundary could answer the question only trivially, because its downstream side is all of England and Wales |
| 2026-11-28 | v1.6, after a feasibility check of sources only. Groups taken from NESO's Day Ahead Constraint Flows and Limits. SEIMPPR23 (South East import) becomes the primary group and FLOWSTH the negative control, replacing B6, which is not a code in the dataset. Binding defined from the day-ahead forecast. Interconnectors counted as zero, with a sensitivity. Units assigned to sides from a substation list fixed at Gate 0, checked against NESO's mapping if shared | The check found 32 group codes. Only the South East import codes are import constraints, and only SEIMPPR23 covers both winters. NESO publishes no actual half-hourly flows. Codes, dates and the diagram were read without any flow or limit value |
| 2026-11-28 | v1.7, after review. Units stated (MEL in MW × 0.5 h; MDO and MDB in MWh). R defined as the size of relief-direction actions, with opposing actions counted, not subtracted. Gas portfolios defined by registered capacity; a portfolio offering nothing cannot be pivotal. Shortfall periods counted separately and excluded from the pivotal share. Peaker slice needs three peaker portfolios. Design choices from the code list and diagram recorded as pre-freeze work. Interconnectors on each relief side listed at Gate 0. Synthetic and real FLOWSTH rules distinguished | Review points checked and adopted. The shortfall rule came from checking the review: under V0, R includes relief that batteries provided, so the remaining units can fall short of R, and every portfolio would otherwise count as pivotal |
| 2026-11-28 | v1.8, after final review. Question and metrics renamed to what public data measure: near-limit forecast periods and relief-side system actions, with conclusions conditional on that proxy. Offer rule applied to batteries as to gas, with capability-only views as sensitivities and the spread described as an accounting sensitivity. BOD fixed at gate closure; offer headroom defined as an integral. A common base for comparing views, with counts by exclusion. Intervals labelled as conditional. Gate 0 adds 95% coverage of joined records and at most 5% unassigned MW, with an in-and-out sensitivity | Review points checked against the plan and NESO's dataset description, and adopted. The common base follows from offered energy rising from V0 to V2, so V0's shortfall periods include every other view's |
| 2026-11-28 | v1.9, after the literature review. §8 no longer frames pivotality as close to a TCLC allegation, and states the licence position as context. A jointly pivotal sensitivity (two and three portfolios) added, with its own disclosure threshold. Portfolios stated to span technologies. PN positioning added to the confounders. CAISO 2019 cited for the multi-view design. v1.3's unverified *IJEPES* (2025) citation dropped | The TCLC covers bids only (Ofgem guidance, 10 June 2024), so §8 misstated the regulatory position for an import group. The other changes follow established practice (PJM's Three Pivotal Supplier test; CAISO's RSI analysis) and published work (Andrés-Cerezo and Fabra, 2023; Hirth and Schlecht) |
| 2026-11-28 | v1.9.1: plain-English edit to WRITING.md. Abbreviations and RSI defined at first use; long sentences split; lists used for multi-part rules; each disclosure threshold stated once, in §8; the B6 history moved from §3.1 to this log. No change of substance | WRITING.md rules 3, 10, 11 and 13 |
| 2026-11-28 | v2.0: project restructured in two parts. Part 1 is an answerability note: the prerequisite questions for any claim of gas-peaker market power behind constraints, each graded answerable, bounded or unanswerable from public data, with grades defined before any is assigned, and published before the freeze. Part 2 is the v1.9.1 pivotality study, which measures the effect of one gap (row 2a, the battery count). Sections renumbered | Data gaps become findings, and Part 1 needs no outcome data, so it can be published before the freeze. On its own it would largely repeat `dispatch-realisation`; Part 2 shows how much one gap moves the answer. Row 2a's state-of-energy entry checked against `dispatch-realisation` (FSoE not published, R5a) |
| 2026-11-28 | v2.0.1, after review. §1 and §3.1 say "gas generators, and peakers in particular", matching Part 2's all-gas metric and peaker slice. Row 1d graded Bounded from NESO's Constraint Breakdown dataset. Row 1c's search recorded; still PROVISIONAL pending NESO. Row 4a names Ofgem's information powers (generation licence standard condition 13; REMIT; Competition Act). Title unchanged pending a decision | Review points checked against the plan and against NESO and Ofgem sources, and adopted. The point on §8's licence wording needed no change: the text already limits itself to constraint-specific conditions and names general competition law |
| 2026-11-28 | v2.0.2: title changed to "What Public Data Can and Cannot Show About Gas Market Power Behind GB Constraints". Repo slug left as the working name until decided | "Local Pivotality" described only Part 2. The new title covers the matrix and the pivotality spread, and claims only what version 1 shows |
| 2026-11-28 | v2.0.3: repo slug set to `constraint-market-power-data`, replacing the working name `gc0166-network-monopoly` | Matches the title; drops "monopoly", which the plan no longer claims to test |
| 2026-11-30 | v2.0.4: matrix rows 2a and 2b cite NESO's email of 26 Nov 2026, published with permission, through `dispatch-realisation` R29 and R31 | NESO uses declarations as submitted, and knows by BM unit which units hold contracts. Neither grade changes: both facts are about what NESO holds, not what is public |
| 2026-11-30 | Adopted `WRITING.md`, `PIPELINE_RULES.md` and `CODING.md`, adapted from `dispatch-realisation`. Additions: words never used of a portfolio, company or unit; a correspondence rule; a pre-freeze guard in code; joins on publish time; disclosure rules applied in code; timestamps parsed in their source's zone; MW and MWh as separate types; strict tools from the first commit, with no exempt files | Each addition answers an incident in `dispatch-realisation` (R30, M6, M23, deviation 9, the `git add -A` commit, the late adoption of lint rules) or a commitment in this plan. Writing the rules before any code exists avoids exemptions |
| 2026-11-30 | All source reads go through `src/cmpd/access.py`. Before the freeze it builds only field-name, distinct-code, time-range and dataset-file requests, refuses any column not declared in a dataset's schema, and rejects replies with unrequested columns. The guard lifts only when the config says frozen and the freeze tag exists. The two query scripts of 28 November are replaced by `cmpd.probe` | `PIPELINE_RULES.md` §16 and `CODING.md` §5.9: deciding before looking is enforced in code |
| 2026-11-30 | v2.1: event audit added (§5.7), in two stages. (1) Method development on winter 2024–25 behind SEIMPPR23, a window Part 2 never uses, opened only after metadata checks, Gate 0, Part 2's definitions and mapping rules committed, the tests fixed and a first prediction written. (2) The frozen method run once in the scoring run. Each explanation has a written test with three results: ruled out, not ruled out, cannot be tested. The access module allows value reads for the named window only, and refuses to start if it overlaps any plan window. Differences between windows are reported as description. Worked examples are published as Part 1's addendum | Two reviews checked. Adopted: the sequence; the GC0166 limit; predictions written before reading. Not adopted as written: that the windows share "only the data structure" (same constraint, plants and companies, so Part 2's choices are committed first); that divergence is "a finding" (GC0166, fleet growth and new service terms confound it); a metadata check of BOD (BMRS has no request that returns BOD without values, so documentation is used); an MDO test for 2024–25 (MDO did not exist; MEL × 0.5 h is used); voltage and inertia as unanswerable (bounded by daily totals, row 1d) |
| 2026-11-30 | v2.1.1: the event audit's cross-check with NESO's skip measure covers the method window from 1 December 2024, since NESO publishes no November 2024 file; the window itself is unchanged. NESO's Skips Behind Constraints files added to the sources, to check by field names. The access module gains a counts-per-day query, and the probe `days` and `fields` commands | File listing of 30 November. The window keeps its dates so that it mirrors the confirmatory window; the event audit's own definition does not depend on NESO's files |
| 2026-11-30 | v2.1.2: a missing row for a group is missing data, excluded and counted, not a half-hour below the limit. The clock of the constraint dataset's time field is PROVISIONAL until Gate 0. Row 1b's basis records that NESO's unit-level skips file names no constraint. §6 records the metadata read on 30 November, including which confirmatory-window days have rows. The probe lists partial and over days, and reads the constraint names in NESO's skips file | Day counts of 30 November: SEIMPPR23's rows are missing on the exact days its variant ran, so a missing row is not evidence of a quiet day. Two days with more rows than expected fit a fixed 48 rows a day. The confirmatory-window day counts show presence only, and Gate 0 needs them |
| 2026-11-30 | v2.1.3: the constraint dataset's time field is UK local time. The repeated autumn hour is excluded and counted, as is every duplicated half-hour. NESO's skips file covers December 2024 to August 2026; its constraint names are matched to the forecast codes by an explicit table fixed at Gate 0 | Rows per day, listed on 30 November: 46 on both spring changes and 50 on the 2025 autumn change, as local time requires. This refutes the reading in v2.1.2 that the dataset writes 48 rows every day: its two "over" days were whole days written twice (96 rows), not clock changes. Choosing between duplicate rows would mean reading values, so none is chosen. Four skips-file names differ from the forecast codes only by separator |
