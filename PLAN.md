# PLAN — What Public Data Can and Cannot Show About Gas Market Power Behind GB Constraints (`constraint-market-power-data`)

*v2.1.22, draft for review. Registered at tag `v1.0-registered`, DOI [10.5281/zenodo.24844853](https://doi.org/10.5281/zenodo.24844853) (§8, item 4); not frozen until Gate 1 passes. Two parts: an answerability note and the pivotality study. Version history is in the decision log (§14).*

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
- **Bounded:** a public source gives an upper or lower limit, or a proxy whose direction of bias a source establishes.
- **Unanswerable:** no public source establishes it or bounds it usefully.

A grade says whether a public source can establish the fact. It does not say whether the source's records cover every unit and date in scope. That is coverage, shown in its own column: counted at Gate 0 where Gate 0 counted it, otherwise checked at the scoring run (§8).

A proxy whose direction of bias no source establishes is not a bound. Its row is graded Unanswerable, and the proxy is named in the basis.

A grade rests on source documents and Gate 0 counts only (§8), never on a flow, limit, offer or gas unit value. A grade not yet checked against its source is PROVISIONAL. Each grade records the source, the date it was checked, who holds the missing data, and what disclosure would raise the grade.

### 3.3 The matrix

Grades as of 2 December 2026, after the source checks of that afternoon. Rows that cite `dispatch-realisation` take its finding as given; this note does not re-derive it. Coverage figures are for the baseline window (§6).

| # | Prerequisite | Grade | Coverage | Basis | What would raise it |
|---|---|---|---|---|---|
| **Network** | | | | | |
| 1a | When a constraint bound | Unanswerable (PROVISIONAL) | Gate 0: exactly one forecast row in 6,958 of 7,006 half-hours for SEIMPPR23 (99.31%) and 6,872 for FLOWSTH (98.09%) | Proxy: NESO's day-ahead forecast flows and limits (§5.1). NESO publishes no actual flows. The forecast leaves out NESO's expected relief actions, and no source establishes the direction of its day-ahead error. NESO's Data Portal has no actual-flow dataset (seven searches, 2 Dec 2026). NESO's Thermal Constraint Costs give outturn cost by day and constraint group, including SEIMP but not FLOWSTH. If NESO confirms that SEIMP is SEIMPPR23's boundary, a day with no SEIMP cost bounds the half-hours in which SEIMPPR23 bound, and the row rises to Bounded for SEIMPPR23 at daily resolution | NESO publishing actual half-hourly flows and limits by constraint; NESO confirming what SEIMP covers |
| 1b | Which units sit on the relief side | Bounded | Gate 0: SEIMPPR23 100.00% of candidate MW with Enfield bracketed, 94.41% with Enfield unassigned; FLOWSTH 98.19% (§8) | Hand mapping from NESO's diagram, the TEC register and DNO registers (§8). The bound is the scoring run's sensitivity with every unassigned unit placed on, then off, the relief side. NESO maps units to constraints but does not publish the mapping (skip-rate methodology v1.0, 15 Oct 2026). Its unit-level Skips Behind Constraints file names units and months but no constraint (field names, checked 30 Nov 2026) | NESO publishing its unit-to-constraint mapping |
| 1c | How strongly each unit relieves the limit | Unanswerable (PROVISIONAL) | — | Needs network sensitivity factors by period. None found in a search of NESO's site on 28 Nov 2026; NESO publishes a map of named boundaries and has said it has no translation table for them. Asked of NESO on 30 Nov 2026 | NESO publishing sensitivity factors with the mapping |
| 1d | Whether gas was needed for voltage, inertia or long runs | Bounded | Not counted | NESO's Constraint Breakdown dataset gives daily costs and volumes of constraint actions by category (inertia, voltage, thermal), not by action, unit or constraint. A day's category totals cap what any half-hour in it contains. Long-run needs are not recorded | NESO tagging each action with its category |
| **Supply** | | | | | |
| 2a | Energy each battery could deliver | Unanswerable | — | MDO and MDB cannot be verified from public data, and NESO uses them as submitted; no state-of-energy series is published; no register records usable MWh (`dispatch-realisation`: R5a, P4a, R31) | Filling the existing energy field in public registers, keyed to BM units |
| 2b | Capacity already committed to reserve or response | Bounded | — | Auction results give contracted MW by auction unit, which is not a BM unit; R27 is a failure to link the two, not evidence that any unit held a contract. NESO knows, by BM unit, which units hold contracts, but does not publish it (R29). Participants must hold back, within MDO and MDB, the energy their contracts need (M12, R31), so a contract can only reduce what a battery can give the BM: apparent availability is an upper limit (§9) | NESO publishing auction results keyed to BM units |
| 2c | What interconnectors could offer | Bounded | — | Flows follow cross-border trading; some submit Balancing Mechanism offers (§5.3). Counting them as zero understates supply, so the direction is known | — (structural; a sensitivity bounds it) |
| 2d | Who controls each unit's dispatch | Unanswerable | — | Proxy: BMRS lead party, with parent company from company records as a second proxy (§5.4). The lead party is not always the owner or optimiser (`dispatch-realisation` I4, a known limitation recorded there as PROVISIONAL, not a measured result). Grouping by lead party can split one owner's units or pool several owners' units under one optimiser, and no source establishes which effect dominates | Publishing the optimiser or controlling party for each BM unit |
| 2e | What each unit offered, and which offers NESO accepted | Answerable | Not yet counted by unit; checked at the scoring run (§8) | BMRS publishes bid-offer data (BOD), accepted actions (BOALF), physical notifications (PN) and maximum export limits (MEL) by BM unit. PN, MEL and BOALF were checked in `dispatch-realisation`. Elexon's API specification (read 2 Dec 2026) gives BOD's offer and bid prices and levels by BM unit, pair and settlement period, and BOALF's `soFlag` with each acceptance. The specification does not define `soFlag` or state how far back the data go (§12) | — (coverage, not the grade, is open) |
| **Requirement** | | | | | |
| 3a | How much relief each constraint needed | Unanswerable | — | Proxy: relief-side actions, R (§5.2), which are partly the result of the dispatch under study. No actual flows are published, and no record ties an action to a constraint. NESO's Thermal Constraint Costs tie cost, not energy, to a constraint group by day | NESO tagging each accepted action with the constraint it served |
| 3b | Why a battery was skipped | Unanswerable | — | NESO's skip datasets record each skip's stage, not its reason (`dispatch-realisation` `DATA_SOURCES.md`) | NESO publishing a reason for each skip |
| **Cost, structure and conduct** | | | | | |
| 4a | Each gas unit's marginal and opportunity cost | Unanswerable at unit level | — | No public heat rates, start costs or minimum-run costs by unit; a web search on 2 Dec 2026 found only generic benchmarks, such as DESNZ's electricity generation costs reports | Held by owners. Ofgem can request information from generation licensees (standard condition 13), from market participants under REMIT, and under its concurrent Competition Act powers |
| 4b | Structure: whether one portfolio was pivotal | Unanswerable | — | Proxy: Part 2's pivotal share (§5.5), built on the proxies for rows 1a, 2d and 3a. It shows how often, in near-limit periods with relief-side actions, the other portfolios' offered energy fell short of R. It does not show that a constraint bound, or that NESO needed any one portfolio's units | Rows 1a, 1c, 2d and 3a raised |
| 4c | Conduct: whether a portfolio's owner used that position | Unanswerable | — | Needs row 4a and evidence of intent. No constraint-specific licence condition covers import-side offers; in May 2025 Ofgem chose not to consult on extending the TCLC to offers or to import-side constraints (§10) | Row 4a, held by Ofgem in an investigation |

### 3.4 Evidence and timing

Gate 0 (§8) supplies two numbers for the grades: the share of registered MW the hand mapping assigns to a side (row 1b), and the share of the baseline window's half-hours with exactly one forecast row for each group (row 1a). Both are counts, not values. Coverage of BMRS records is checked at the scoring run (§8), so Part 1 states it as a later check. Part 1 is written after Gate 0 and published before the freeze, so nothing in it can depend on outcome data.

### 3.5 Output

A working note of about 3,000 words: the matrix, its evidence, and a short list of the disclosures that would raise each unanswerable or bounded row, addressed to the body that holds the data. It makes no claim about any portfolio or unit.

The event audit's worked examples (§5.7) follow as an addendum, so that the note is not held for them.

## 4. Part 2: the pivotality question

Part 2 takes row 2a of the matrix (§3.3), the energy batteries could deliver, and measures how much it changes a structural measure of market power. Its answer is conditional on the bounds in rows 1b, 2b and 2c, and on the proxies for rows 1a, 2d and 3a.

**When NESO forecast a constraint to be near its limit and accepted actions to relieve it, how often was one gas portfolio's offered energy needed to cover those actions? And how much does the answer depend on how batteries are counted?**

A **constraint** is a limit on how much power can flow across a boundary in the transmission network. When flow nears the limit, NESO pays units on one side to raise output, or cut demand, to relieve it. A **portfolio** is the set of units controlled by one company.

A portfolio is **pivotal** when the rest of the zone cannot cover those actions without it. A pivotal company can name its price, however many rivals it has. Batteries could remove that leverage, but only if they are counted, and public data allow three ways to count them, none verified (§5.3). Version 1 reports the pivotal share under each. The gap between the three counts shows how much the answer depends on counting. It does not show that batteries would have removed pivotality.

The wording is narrow because public data are narrow:

- NESO publishes a day-ahead *forecast* of each constraint's flow, not whether it bound on the day (§5.1). Version 1 therefore measures **near-limit periods**.
- NESO flags actions on the side of a boundary that would relieve it, but not which constraint each action served (§5.2). It publishes the daily cost of thermal constraints by group, not by action or half-hour. Version 1 therefore measures **relief-side actions**.

Every finding is conditional on both.

**Why it matters.** Suppose gas pivotality behind constraints turns on battery availability that no one outside NESO can check. Then any claim about local market power, from any side, rests on the data gap that `dispatch-realisation` documents. Suppose instead pivotality is high however batteries are counted. Then batteries are not the lever. Either answer is useful.

**What version 1 does not claim.** It tests structural pivotality: whether a constraint group has enough offered energy outside one portfolio. It does not study prices, markups, rents, welfare or gas costs. It does not say why NESO skipped a battery, rank sites, or find that any company exercised market power. It reports how often a structural condition held, and how much that depends on a data gap.

## 5. Part 2: definitions

Each definition is fixed in `config/preregistration.yaml` before the gate it governs. After that it changes only through a logged deviation.

### 5.1 Constraint groups and near-limit periods

Constraint groups come from NESO's **Day Ahead Constraint Flows and Limits** dataset. It gives one forecast flow and one limit per group for each half-hour, made the day before. NESO's network diagrams draw each group's boundary and its positive flow direction.

- **Constraint group:** the units on the side of the boundary that must raise output, or cut demand, when the boundary is near its limit. This is the **relief side**.
- **Primary group: SEIMPPR23,** an import constraint around London and the South East, as drawn on NESO's October 2026 England and Wales diagram. Its relief side lies inside the boundary. The code runs from 21 April 2024 to date, so it covers both winters (§6) under one definition. Three related codes are excluded: SEIMPPR21 (13–22 June 2024) and SEIMPPR33 (13 August 2025), which were one-offs, and SEIMP, which ended on 20 April 2024. The code and its dates were checked on 28 November 2026. Gate 0 fixed its boundary from the diagram's vector drawing, its relief side and its sign convention (§8).
- **Negative control: FLOWSTH,** a north–south boundary across England. Its relief side is most of southern England and Wales, so one gas portfolio should almost never be pivotal there. It tests that the pipeline does not find pivotality where none should exist. If FLOWSTH shows a pivotal share above 1% under V0, the pipeline is checked before any other result is reported.
- **Other groups** in the dataset are export constraints, whose relief side is the rest of the country, or did not exist in the baseline winter. They are not scored.
- **Direction.** Each group is scored in one direction: the one in which its relief side must raise output. At Gate 0, the dataset's sign convention for each group is fixed from the diagram's arrows alone, a written source (`PIPELINE_RULES.md` §9). Both arrows point into the relief side, so both groups are scored on positive flow. One example period for each group is shown when the method window opens (§5.7, step 7), as an illustration, not as evidence. If the example contradicts the arrows, the arrows are re-read and NESO asked. The sign changes only if a written source shows the first reading was wrong, by a logged decision before the freeze. The example, shown on 3 December 2026, has positive limits for both groups (`WORKED_EXAMPLES.md` §4), so `Limit_MW` is read in the same positive sense.
- **Near-limit period:** a half-hour in which the group's forecast flow, in its scoring direction, is at least 98% of its forecast limit. This is not evidence that the constraint bound on the day; NESO calls the data a day-ahead snapshot that does not track later changes. Because the forecast is fixed before dispatch, NESO's actions on the day cannot change it. NESO publishes no actual half-hourly flows, and no public record ties an action to a named constraint. NESO does publish the outturn daily cost of thermal constraints by group, which the daily cross-check below uses; a daily cost does not identify half-hours. If half-hourly evidence appears before the freeze, it replaces this definition through a logged change. From 22 April 2024 the forecast leaves out NESO's expected relief actions; every period in every window falls after that date.
- **Daily cross-check: NESO's thermal constraint costs.** NESO's Thermal Constraint Costs dataset gives outturn cost by settlement date and constraint group. Its groups include SEIMP, but not FLOWSTH. It is used as a cross-check only, never in place of the near-limit definition:
  - Each SEIMPPR23 result is also reported over the near-limit periods that fall on days with a SEIMP cost above zero.
  - The share of SEIMPPR23's near-limit periods that fall on such days is reported, and so is the number of days with a SEIMP cost and no near-limit period.
  - NESO is asked whether SEIMP covers SEIMPPR23's boundary. Until it confirms, the cross-check is labelled `PROVISIONAL: GROUP MAPPING`.
  - Cost values are read only when other values may be read: at the scoring run, for the baseline and confirmatory windows, and in the method window once opened (§5.7). Only whether a day's cost is above zero is used, never its size.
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

A unit's **offer headroom** is the extra energy it offered above its PN. Each offer pair's level is that pair's own volume above PN, not an absolute output or a running total: the BSC builds each pair's upper range as FPN plus the sum of the levels of pairs 1 to *n* (Section T, 3.4A.1). So the unit's offered volume is the sum of its offer pairs' levels. Formally, offer headroom is the integral over the half-hour of max(0, min(sum of offer-pair levels, MEL − PN)), in MWh. BOD levels are constant within the half-hour (Section Q, 4.1.3); MEL and PN are interpolated linearly between their published points. MEL enters only inside that integral, so no expression mixes MW and MWh. PN here means the final physical notification, the PN prevailing at gate closure (Section Q, 3.2.2), which BOD levels are measured from.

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

The tag comes from the register entry that Gate 0's hand table links each unit to, never from output in any window:

| Source field | Value | Tag |
|---|---|---|
| TEC register, Plant Type | "OCGT (Open Cycle Gas Turbine)", "Gas Reciprocating" | Peaker |
| TEC register, Plant Type | "CCGT (Combined Cycle Gas Turbine)" | Not a peaker |
| DNO register, Energy Conversion Technology 1, with Energy Source 1 "Fossil - Gas" | "Gas turbine (OCGT)", "Engine (combustion / reciprocating)" | Peaker |
| DNO register, as above | "Steam-gas turbine (CCGT)" | Not a peaker |
| Any | CHP, "Other", "Oil & AGT", or a type list mixing gas with storage | Not tagged; listed with its reason; counts in the all-gas metric only |

BMRS fuel type is a cross-check only. BMRS has no gas-engine type, and most embedded units carry no fuel type (checked 30 November 2026). Where BMRS and the register disagree, the unit is listed and resolved by hand, never by choosing one source. One disagreement was found at Gate 0. Grain's two auxiliary GTs (T_GRAI1G, 30 MW, and T_GRAI4G, 29.67 MW) are OCGT in BMRS. The hand table links both to TEC's Grain project, which is listed as CCGT. They are resolved as not peakers: they are auxiliary GTs within a CCGT complex, not standalone peaking plant. A **peaker portfolio** is a gas portfolio whose gas capacity in the group is all peaking plant. Mixed portfolios count only in the all-gas metric.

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

The bootstrap draws days from the window with replacement, as many as the window holds, and recomputes each share from the drawn days' pooled numerator and denominator. The interval runs from the 2.5th to the 97.5th percentile of 10,000 replicates. One set of draws serves every view, metric, slice and Enfield run, so views are compared on the same drawn days. A replicate with an empty denominator is counted and reported. The seed is 20261204, through numpy's `SeedSequence`.

A sensitivity draws circular blocks of 7 consecutive days instead of single days. Near-limit days may come in runs, from an outage or a cold spell, and single-day draws would then give intervals too narrow. It uses the seed's second stream. The config's `definitions.pivotality.interval` block holds these settings.

### 5.6 Adoption

A battery counts under V1 only from its own adoption date: its first non-default MDO or MDB submission (M4a). Before that date, its V1 energy is MEL × 0.5 h. Under the old 30-minute rule, MEL was the power a unit declared it could hold for 30 minutes (R25).

### 5.7 Event audit, and its method-development window

**The event audit takes each half-hour in which NESO accepted a gas unit's offer, as a system action, while a battery on the same relief side offered and received no instruction. It asks which explanations public data can rule out.** It turns each grade in the matrix (§3.3) into a count over real events. It describes; it does not find the reason for any decision, and NESO's reasons are not public (row 3b).

**Event.** A half-hour *t* in a near-limit period (§5.1) of SEIMPPR23 and a gas unit *p* (§5.4) on the relief side, such that:

- *p* has an accepted offer (BOALF) covering *t* that carries the system-action flag (`soFlag`), as R does (§5.2); and
- at least one battery on the relief side is **passed over** in *t*: its BOD fixed at gate closure for *t* has an offer above its PN, and it has no acceptance of any kind covering *t*.

A pair whose gas energy in *t* is below the energy tolerance (0.5 MWh, see Tolerances) is reported apart, as a count, and is not an event: so small a step cannot be told from zero.

The primary unit of count is the pair (*t*, *p*). The pair (*t*, *p*, *b*), for each passed-over battery *b*, is a secondary view. Counting by (*t*, *p*, *b*) alone would make one half-hour with twenty idle batteries twenty events.

Reported beside the events, never in them:

- acceptances of *p* without the system-action flag, as a sensitivity;
- batteries with an acceptance in the opposite direction in *t* (a bid), counted as "instructed in the opposite direction";
- passed-over batteries split by their PN in *t*: negative, zero or positive. A count only, not a test.

A **battery** is a unit whose register entry, linked in Gate 0's hand table, lists storage and no gas plant. A unit whose entry lists both gas and storage, such as Thurrock's six units ("Energy Storage System; Gas Reciprocating"), is neither *p* nor *b*. It is listed with its reason, and a labelled sensitivity counts it as a gas unit. The register does not say which of Thurrock's units are engines and which storage, and units are never tagged by name (`PIPELINE_RULES.md` §9).

A register entry that lists storage with solar PV and no gas, as at Cleve Hill and Bulphan Fen, counts as a battery, whichever of its units are the solar ones; the register does not say. A labelled sensitivity leaves out every unit whose entry lists PV. A unit with no plant type in its linked register entry, such as Hutton (E_ARNKB-2), is neither *p* nor *b*. It is listed with its reason, and a labelled sensitivity counts it as a battery where a written source in Gate 0's hand table says it is storage. By this rule SEIMPPR23's relief side has 20 batteries: 12 with storage-only entries and 8 at the two PV sites.

Peaker events, with *p* a peaker (§5.4), are a subset, computed and published only where §10 allows. SEIMPPR23's relief side has two peaker portfolios, so no peaker count for it is published. Enfield (§8) can be *p*. Every count is computed with Enfield inside and outside.

This is the project's own definition of a battery passed over, not NESO's skip measure. Where NESO's in-merit files cover the window (in the method window, from 1 December 2024), NESO's measure is reported beside it as a cross-check, never in its place.

**Tests.** Each explanation gets one of three results for each (*t*, *p*, *b*): *ruled out*, *not ruled out*, or *cannot be tested*. The tests below are fixed, with every threshold, before any value in the method-development window is read (step 4 below), and changed afterwards only by a logged decision before the freeze. Energies are in MWh over *t*; *p*'s accepted energy in *t* is the energy of its system-action acceptances above its PN.

| # | Explanation | Test | Expected result |
|---|---|---|---|
| E1 | Price | Ruled out if *b*'s lowest offer price across its offer pairs, in BOD at gate closure for *t*, is strictly below the highest offer price among *p*'s accepted pairs in *t*. A tie leaves E1 not ruled out. *p*'s accepted pairs and prices come from Elexon's acceptance-price data (§12) | Can rule out |
| E2 | The gas unit was already committed | Not ruled out if either: (a) *p*'s output rose from zero under an acceptance that started before *t*, and *t* starts within *p*'s MNZT of that rise; or (b) the acceptance covering *t* was issued before *b*'s gate closure for *t*. Otherwise ruled out. MNZT is the value published by the time of the acceptance (`PIPELINE_RULES.md` §17) | Can rule out. Dynamic data show why gas was called early or kept on, not that its limits forced the choice |
| E3 | Battery power | Ruled out if *b*'s offer headroom in *t* (§5.3) is at least *p*'s accepted energy in *t*. This tests the power *b* offered over the half-hour | Can rule out |
| E4 | Battery energy | Ruled out if *b*'s declared energy is at least *p*'s accepted energy in *t*. Declared energy is MEL × 0.5 h in the method window, under the 30-minute rule, and MDO at gate closure in the confirmatory window. A second, labelled result compares it with *p*'s accepted energy over *p*'s whole acceptance | Bounded: declared, not verified (row 2a). One test per window |
| E5 | Contract commitments | Testable only where an auction unit maps cleanly to *b*; R27 found no such unit-week | Cannot be tested, in practice |
| E6 | Location | *b* and *p* are on the same side by construction. Equal effect on the limit cannot be tested (row 1c) | Cannot be tested |
| E7 | Voltage or inertia | No per-event test. The event is marked when NESO's Constraint Breakdown shows a voltage or inertia cost above zero that day. The dataset is GB-wide and daily, not by constraint (row 1d). Only whether the cost is above zero is used | Cannot be tested; day marked as context |
| E8 | NESO's reason | None | Cannot be tested (row 3b) |

**From batteries to events.** For each explanation, (*t*, *p*) is ruled out when it is ruled out for at least one passed-over battery. This asks whether any battery on the relief side was a viable alternative. The headline count is stricter: (*t*, *p*) is **unexplained by public data** when one passed-over battery has all of E1–E4 ruled out. Explanations are never ruled out by different batteries in the same headline count. A second, labelled result pools the passed-over batteries with E1 ruled out: (*t*, *p*) counts when E2 is ruled out, their combined headroom meets E3 and their combined declared energy meets E4. E2 does not depend on the battery, because every unit's gate closure for *t* is the same time. Pooling only adds ways to rule out E3 and E4, so the pooled count is never below the headline count.

**Tolerances.** A test rules out only when the margin exceeds the rounding of its inputs. BMRS publishes BOD, BOALF, PN and MEL levels as whole MW (§12), so each can be out by 0.5 MW and a difference of two by about 1 MW. Over a half-hour that is 0.5 MWh, the tolerance for E3 and E4. Prices use £0.01/MWh: the BSC requires offer and bid prices to two decimal places (Section Q, 4.1.3). Both go into `config/preregistration.yaml` at step 4.

**The basis of BOD levels, settled 2 December 2026.** BSC Section T (3.4A.1) builds each offer pair's upper range as FPN plus the sum of the levels of pairs 1 to *n*. So a level is that pair's own volume above PN, and §5.3 uses the sum of the offer pairs' levels. The BSC also requires offer prices not to fall as the pair number rises (Elexon's simple guide to Section Q, v50.0), so *b*'s lowest offer price in E1 is its pair +1 price.

**Reported:** for each explanation, the number of (*t*, *p*) in each result, with the (*t*, *p*, *b*) counts beside them; the headline count of (*t*, *p*) unexplained by public data, and the pooled count. Counts follow the disclosure rules (§10).

**Method-development window: winter 2024–25.** The method is built and tested on 6 November 2024 to 31 March 2025, behind SEIMPPR23, a window no part of Part 2 uses. It involves the same constraint, mostly the same plants and the same companies as Part 2. So it can teach about Part 2's units, not only its data, and the order below keeps it from shaping Part 2's choices:

1. **Metadata checks.** Done 2 December 2026. NESO's in-merit files cover 1 December 2024 to 31 March 2025 (listed 30 November). BMRS serves BOD for every settlement period of all 146 days of the window, by a market-wide count with no values (`cmpd.probe bmrs-coverage`, §6). Whether every relief-side unit has records is checked at the scoring run (§8).
2. **Gate 0, counts only** (§8).
3. **Part 2's definitions committed.** §5.1–5.6 and Gate 0's mapping rules are written into `config/preregistration.yaml` and committed. The commit is named in the decision log. Done 2 December 2026, commit fe457e6 (`definitions` block).
4. **Tests fixed.** The event definition, tests E1–E8, the rule from batteries to events and the tolerances are written into the config and committed. Done 2 December 2026 (`event_audit` block).
5. **First prediction.** The expected share of (*t*, *p*) in each result, and the expected number of events and of unexplained events, for the method window, are written down and committed. Each figure has a central value, from one coherent central scenario (a typical winter: roughly the median count, not the mean), and a 90% prediction interval. Figures are derived from three coherent scenarios (low-event, central, high-event), each built in stages from stated assumptions; the scenario sheet is committed with the figures. Each assumption names its source, or says that no seen source gives a rate, in which case its interval is wide. Registered capacity bounds what units could do; it is never used as a rate of offers, prices or dispatch. The figures are elicited: the central value is the writer's central scenario and the interval a subjective 90% interval, not a calibrated one. Step 7 compares the counts with this prediction, and that is the first evidence of calibration. Each scenario's low and high stages are chosen so that the derived count, not each stage, has the 90% interval. The headline and pooled shares are derived from a chain of shares: E2 ruled out; given that, a passed-over battery with E1 ruled out; given that, one such battery, or such batteries together, with E3 and E4 ruled out. They are not guessed separately. Done 3 December 2026, commit 2188e11 (`predictions/event_audit_method_window.yaml`, written against config commit 7796ed5, v2.1.16): 258 events (90% interval 36 to 1,343), 26 unexplained by the headline rule (1 to 312) and 39 by the pooled rule (2 to 426).

**Information rule for the first prediction.** The method window lies in the past by design. The prediction is blind because no value from the window has been read, not because it was written before the window. It may use any source in §6's lists of what has been seen, whatever its date, and general knowledge named in its reasoning. It may not use any value from the window, or any source that reports one for SEIMPPR23 or its units. A source dated after the window, such as Modo Energy's November 2026 note, describes a later fleet under later rules, and is marked as a weak prior wherever it is used.
6. **Window opened.** `method_development.enabled` is set to true by a logged decision. The access module then allows value reads inside that window only, and refuses to start if it overlaps any plan window (`PIPELINE_RULES.md` §16). Done 3 December 2026 (v2.1.17), after step 5's commit.
7. **Worked examples.** The method runs on the window. What it teaches may change the event audit's method, by a logged decision before the freeze. One example period for each group shows the sign convention fixed at Gate 0 (§5.1). It never changes §5.1–5.6 or Gate 0's mapping rules, except a sign shown wrong by a written source, as §5.1 states. Run 3 December 2026: `WORKED_EXAMPLES.md` gives the counts, four events checked by hand, the sign examples and the comparison with the first prediction.
8. **Second prediction, and freeze.** The expected counts for the confirmatory window are written down, saying what the method window taught. Both are frozen with the rest (§8). Second prediction written 4 December 2026 (`predictions/event_audit_confirmatory.yaml`, against commit bda17fa, v2.1.19): 194 events (90% interval 48 to 915), 6 unexplained by the headline rule (0 to 106) and 9 by the pooled rule (0 to 149). Sheaf, a 249 MW battery commissioning during the window, sets the scenarios' fleets. The freeze follows with the rest.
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
- PN and accepted actions (BOALF) for the battery fleet, 22 June – 16 November 2026, pulled and counted. The dates are corrected from the pull's manifest on 4 December 2026; earlier versions said 30 October. For §5.7 step 8, the days with PN other than zero from 25 June to 5 November 2026 were counted for the 20 relief-side batteries. Rows from 6 November on were filtered out unprinted;
- BMRS reference data;
- NESO auction results by unit;
- Modo Energy's November 2026 note on dispatch counts and hold lengths.

**Seen for this project, on 28 November 2026:**

- the 32 group codes in NESO's Day Ahead Constraint Flows and Limits dataset, with each code's first and last timestamp and row count, read by query without requesting any flow or limit;
- NESO's October 2026 England and Wales network diagram.

**Seen for this project, on 30 November 2026:** NESO's skip-rate dataset's file list; the field names of its two Skips Behind Constraints files; and SEIMPPR23's rows per day from 21 April 2024 to 28 November 2026. The day counts show which days in every window, the confirmatory one included, have rows. No flow, limit or skip volume was read.

**Also seen on 30 November 2026, for Gate 0:**

- the forecast dataset's row count for each half-hour of the baseline window, for SEIMPPR23 and FLOWSTH (timestamps and counts only);
- the vector geometry and labels of NESO's October 2026 diagram;
- the TEC register: sites, plant types, status and, as reference data, registered MW;
- UK Power Networks' Embedded Capacity Register and LTDS circuit table; SSEN's Embedded Capacity Register and SEPD LTDS (grid supply points and bus names only);
- BMRS BM unit reference data, including registered generation capacity;
- NESO's GSP–Gnode lookup (2018);
- published landing points of offshore wind farms.

No flow, limit, offer, PN, MEL, MDO, MDB, accepted or metered volume was read.

SEIMPPR23 has 43,784 rows from 21 April 2024 to 28 November 2026. Days with no rows, which §5.1 treats as missing data:

| Window | Days with no rows | Dates |
|---|---|---|
| Method development | 9 | 6–13 Nov 2024; 23 Feb 2025 |
| Baseline | 1 | 16 Nov 2025 |
| Confirmatory, to 28 Nov 2026 | 3 | 11–13 Nov 2026 |

**Forecast coverage, Gate 0 (30 November 2026).** Rows per half-hour, baseline window. SEIMPPR23 has exactly one row in 6,958 of 7,006 half-hours (99.31%), and FLOWSTH in 6,872 (98.09%). No half-hour has more than one row. FLOWSTH has no rows on 10 and 14 December 2025, or from 00:00 to 18:30 on 26 March 2026.

**Forecast coverage, method window (2 December 2026).** SEIMPPR23 has exactly one row in 6,459 of 7,006 half-hours (92.19%), and no half-hour has more than one. No rows on 6–13 November 2024 and 23 February 2025; partial days 14 November 2024 and 21, 22 and 24 February 2025. Gate 0's 95% rule applies to the baseline and scoring windows, not to the method window; the worked examples report this coverage.

**Also seen on 2 December 2026, for Part 1's source checks:**

- the titles of NESO Data Portal datasets returned by seven searches ("constraint", "boundary", "flow", "intraday", "real time", "outturn", "limit");
- the field names of NESO's Thermal Constraint Costs, OTF Network congestion data, 24 Months Ahead Constraint Limits and System Operating Plan datasets;
- for Thermal Constraint Costs, each file's distinct constraint groups (ESTEX, SCOTEX, SEIMP, SSE-SP, SSHARN, SWALEX) and first and last dates (1 April 2021 to 23 November 2026);
- Elexon's Insights API specification (endpoints and field names only).

No cost, limit or flow value was read.

**Also seen on 2 December 2026, for the event audit's step 1 (§5.7):**

- BMRS BM unit reference data again, for lead parties;
- BMRS's market-wide count of BOD records per settlement period for 6 November 2024 to 31 March 2025 (`/data-status/BOD`). No BOD value was read;
- the BSC's text on bid-offer pairs: Section Q, 3.2 and 4.1, and Section T, 3.4A (Elexon's digital BSC), and Elexon's simple guides to Sections Q and X-1.

**Also seen on 3 and 4 December 2026, for the event audit's steps 7 and 8 (§5.7):**

- the file list and field names of NESO's Constraint Breakdown dataset, with no rows. Its values for the method window were then read inside the open window;
- `dispatch-realisation`'s public repository: its manifests and summary outputs, which hold no value by unit;
- the titles of web search results on when Sheaf (T_SANDB-1) and Cleve Hill's battery units began operating;
- energycount.co.uk's page for Sheaf, read on 4 December 2026 for status and dates only. It gives 249 MW and cites an Elexon REMIT notice of September 2026 expecting commissioning from October and full capacity in late November 2026. It also gives Sheaf's status that day, "not yet running in full", which is information from the confirmatory window. No output figure was read and the page's data file was not opened. The second prediction rests on the September notice, not on that status.

**Not seen:** any flow, limit or constraint cost value outside the method window, any unit's BOD or any gas unit's data outside it, and any data after 16 November 2026 beyond the day counts, date ranges and Sheaf's status line above. The confirmatory window is frozen before any of its data are pulled, and the access module refuses its days until 1 April 2027, the day after it closes, frozen or not (§8).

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
| Synthetic events with planted explanations: a cheaper battery offer, a gas unit inside its MNZT, too little battery headroom, too little declared energy, and two batteries that each rule out a different explanation | Each event's result for E1–E4 known; the two-battery event is not unexplained | Every planted result recovered exactly (§5.7) |

Each synthetic group runs 100 times. Run *i* draws from child stream *i* of seed 20261205, so adding a test never shifts another test's draws. These settings are in the config's `known_answer` block, committed before the first run. A missed band stops real scoring until a logged deviation fixes the cause, not the count.

## 8. Gates

1. **Gate 0, data feasibility.** Confirm each of these:
   - **Groups:** the reading of SEIMPPR23 and FLOWSTH, and each one's sign convention from the diagram's arrows. The example period follows in the method window (§5.1).
   - **Substation list:** every transmission substation near each boundary, assigned to a side from NESO's diagram, fixed and committed before any unit is mapped. Boundary lines are taken from the PDF's vector strokes. A substation takes the side of its symbol's centre, never its label.
   - **Unit assignment:** each BM unit is linked by hand to a register entry, which gives it a site and then a side. There is no fuzzy matching. In order:
     - Transmission units, by their TEC connection site. Offshore wind, by the onshore landing point named in a written source: an Ofgem OFTO document, the OFTO's or developer's page, or a DCO document.
     - Distribution units, by the grid supply point in the DNO's Embedded Capacity Register.
     - A transmission-contracted unit whose TEC site is a DNO substation takes the grid supply point that the DNO's register gives that substation. Where the register lists the TEC site itself as a grid supply point, the placement is firm. Where the register names the substation only at a lower voltage, the placement is flagged `PROVISIONAL: VIA ECR SUBSTATION`.
     - A distribution unit whose site postcode comes from a written source (an asset record or the Capacity Market register) takes the GSP of any DNO register entry at the same full postcode. The postcode, not the asset, gives the GSP. Where entries at that postcode sit under different GSPs, the unit is unassigned. Where the register entry's capacity differs from BMRS's, the placement is flagged `PROVISIONAL: ASSET MISMATCH`, but the GSP stands. Where only the postcode district is known, the placement is provisional (`PROVISIONAL: POSTCODE DISTRICT`) and requires every register entry in the district to be under one GSP.
     - A grid supply point not drawn on the diagram takes the side of the grid supply points it shares substations with in the DNO's LTDS, when all of those agree. Otherwise it is unassigned.
     - Otherwise, a unit takes its GSP group's side, but only where every GSP that NESO's GSP–Gnode lookup lists in that group, and that the diagram draws, lies on one side.
       - This holds for six groups wholly south of FLOWSTH and five wholly north, but for none across SEIMPPR23.
       - East Midlands (`_B`) and Midlands (`_E`) straddle FLOWSTH.
       - Merseyside & North Wales (`_D`) is not used. The 2018 lookup lists Imperial Park (Newport, South Wales) in it, which is taken to be an error in the lookup, not a placement.
       - Convention: a GSP not drawn on the diagram, in a group that passes the test, is assumed to lie on the group's side. This is a convention, not a finding.
     - A transmission unit whose TEC site is not on the diagram, where every node drawn near that site lies on one side, takes that side. It is flagged as an off-diagram site.
     - A unit with no register entry whose BMRS name is the name of a diagram node takes that node's side, flagged as name-only. This is a weaker written source than a register entry. Adopted but unused at Gate 0: no unit depends on it.
     - Not counted at all, and listed:
       - interconnectors and supplier, secondary and virtual units (`I_`, `2__`, `S_`, `V_`, `G_`), which are not plant;
       - units that are not generating plant, where the BMRS name marks station demand, station supply or a synchronous compensator, or the unit is the demand unit of a site whose generation has its own BM unit. Batteries and pumped storage are generating plant and are never excluded under this heading;
       - units with no TEC row in any status that a written source shows out of service since before the baseline window.

     These exclusions apply to the Gate 0 MW test only. The units stay in the data used for the event audit (§5.7), where a synchronous compensator such as Rassau may explain an action taken for voltage or inertia.

     **The test.** The share is computed over candidate registered MW: units placed on the relief side plus unassigned units. Units placed off the relief side cannot be on it, so they are left out. At least 95% must be on the relief side. Capacity is BMRS `generationCapacity`, read as reference data.

     **Sensitivities, reported with every result:**
     - group-rule placements counted as unassigned;
     - off-diagram-site and name-only placements counted as unassigned;
     - both together;
     - each excluded closed or out-of-service unit counted as unassigned;
     - excluded demand and synchronous-compensator units counted as unassigned at their registered MW;
     - provisional landing points counted as unassigned;
     - postcode placements flagged provisional counted as unassigned;
     - placements through a register substation at a lower voltage counted as unassigned.

     A sensitivity counts a refused placement as unassigned whichever side it was on, so a refused placement off the relief side enters the denominator.

     The report names every placement or exclusion without which a group fails, and states the margin in MW. Firm placements larger than the margin are counted, not named. `python -m cmpd.probe unit-assignment <group>` recomputes every figure here from the committed hand tables and the config.
   - **Bracketed unit (SEIMPPR23).** Enfield (T_EECL-1, 444 MW CCGT, Brimsdown 132kV) has no side, because Brimsdown's circuits run to substations on both sides of SEIMPPR23. It is left out of the 95% and 5% shares. Placed inside or outside, SEIMPPR23 has 100.00% assigned, because no other unit is unassigned. Both pass. Counted as unassigned, it gives 94.41% and fails, so SEIMPPR23's Gate 0 pass depends on the bracket. From the scoring run on, every SEIMPPR23 result is computed twice, once with Enfield inside and once outside, and a result is reported as holding only if it holds in both runs. If a written source later places Brimsdown, that run becomes the main one and the other is kept as a sensitivity.
   - **NESO's mapping:** if NESO shares its own unit-to-group mapping, the hand mapping is compared with it and every difference reported.
   - **Forecast coverage:** over the baseline window, at least 95% of half-hours must have exactly one forecast row for each group. The count uses timestamps only. Missing and duplicated half-hours are listed with their reason (§5.1), never filled. Gate 0 counts over all half-hours, not near-limit periods, because finding near-limit periods needs flow and limit values.
   - **BMRS coverage** is not checked at Gate 0. BMRS counts records without returning values only market-wide (`/data-status/BOD`, by settlement period), not by unit, and the access module reads NESO's datasets only. It is checked at the scoring run (item 7).
   - **Unassigned capacity:** at most 5% of each group's registered MW. The scoring run reports a sensitivity with every unassigned unit placed first on the relief side and then off it.
   - **Peaker tags:** the tagging rule (§5.4).

   **Gate 0 results (30 November 2026).**

   | Item | SEIMPPR23 | FLOWSTH |
   |---|---|---|
   | Sign convention | Positive flow (arrow into the boundary) | Positive flow (arrow south) |
   | Substations on the relief side | 40 | 117 |
   | Forecast coverage | 99.31%, pass | 98.09%, pass |
   | Relief-side MW assigned | 100.00%, pass (Enfield bracketed; 100.00% with Enfield inside) | 98.19%, pass |
   | Unassigned MW | 0.00%, pass | 1.81%, pass |
   | Margin before failing | about 395 MW | about 1,060 MW |
   | Excluded, listed | 6.9 MW (Grain synchronous compensator; Dungeness B station demand) | 636 MW (Baglan Bay 532 MW, out of service; Rassau 49 MW; demand units 55 MW) |
   | Peaker tags | Rule fixed (§5.4) | Rule fixed (§5.4) |

   | Sensitivity | SEIMPPR23 | FLOWSTH |
   |---|---|---|
   | Group-rule placements as unassigned | 100.00% (none used) | 95.75% |
   | Off-diagram-site and name-only placements as unassigned | 100.00% (none used) | 96.76% |
   | Both | 100.00% | 94.38%, fails |
   | Baglan Bay counted as unassigned | n/a | 96.56% |
   | Off-diagram-site placements and Baglan both as unassigned | n/a | 95.18% |
   | Not-generating units as unassigned at registered MW | 99.91% | 97.86% |
   | Provisional landing points (Sheringham Shoal, Gunfleet Sands, Robin Rigg) as unassigned | n/a | 96.02% |
   | Provisional postcode placements (Hutton, Flitwick, Thame Road) as unassigned | 98.18% | 97.75% |
   | Register-substation placements (Corby, Fort Dunlop) as unassigned | n/a | 97.12% |
   | Enfield counted as unassigned instead of bracketed | 94.41%, fails | n/a |

   Both groups pass. SEIMPPR23's pass depends on bracketing Enfield. No single judgment decides FLOWSTH's pass: it fails only if the GSP-group rule and the off-diagram-site and name-only placements are refused together. FLOWSTH would fail with about 1,060 MW more unassigned, and SEIMPPR23 with about 395 MW more. Neither group's pass depends on the postcode rule: without it, SEIMPPR23 has 96.87%, and FLOWSTH keeps 98.19%, with those units placed by the GSP-group rule instead.

   If SEIMPPR23 fails, version 1 stops at FLOWSTH and reports why. If FLOWSTH fails, version 1 stops.
2. **Part 1 published.** The answerability note (§3), with Gate 0's counts, before the freeze.
3. **Event-audit method** (§5.7, steps 3–8): Part 2's definitions committed, tests fixed, first prediction written, window opened by a logged decision, worked examples run, second prediction written. The worked examples are published as Part 1's addendum.
4. **Registration.** Once items 1–3 are done, the plan is tagged `v1.0-registered` and given a Zenodo DOI from a GitHub release. The DOI fixes in time the definitions, the event audit's tests and both predictions, while Gate 1 is still to come. Registration is not the freeze: the config stays unfrozen and the access module's guard stays on. A change after registration is logged as such in §14, with its reason, and the freeze's DOI is a new version of the same record.
5. **Gate 1, known answers.** Every band in §7 passes.
6. **Freeze.** `config/preregistration.yaml` is locked and tagged, with a Zenodo DOI, before any confirmatory data are pulled. The config's `frozen: true` and the tag `v1.0-freeze` go in the same commit. The freeze lifts the guard for every window but the confirmatory one, whose days stay refused until 1 April 2027, the day after it closes, so that the scoring run is the first look at them. A rule this plan leaves open to NESO's reply (§5.1) stays as written if NESO replies after the freeze; the reply is reported beside the results and not applied.
7. **One scoring run,** after the confirmatory window closes on 31 March 2027, including the event audit. It starts with a coverage check of the baseline and confirmatory windows: at least 95% of near-limit periods must have complete records. A complete record has the forecast flow and limit; BOALF, BOD, PN and MEL for every assigned unit; and MDO for every adopted battery. The rest are listed, never filled. A group that falls short is handled as a Gate 0 failure: if SEIMPPR23 fails, version 1 reports FLOWSTH alone and says why; if FLOWSTH fails, version 1 stops.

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
| Neighbouring days alike | Intervals too narrow | Block bootstrap by day, with 7-day blocks as a sensitivity; intervals labelled as conditional on mapping and R |

## 10. Disclosure

These rules apply to both parts. Part 1 makes no claim about any portfolio or unit, so only the licence paragraph below bears on it.

A finding of pivotality is close to a finding about a company's market power. A portfolio-level result could be read as an allegation under general competition law, whatever the licence position. So:

- **Public:** results by group and view, never by named portfolio. No result is published if it would identify a portfolio:
  - a group result needs at least three gas portfolios;
  - the peaker slice needs at least three peaker portfolios, whatever the group's count of gas portfolios;
  - a jointly pivotal result for k portfolios needs at least k + 2 gas portfolios, so that no result describes all of a group's gas portfolios at once;
  - an event-audit count (§5.7) needs events involving at least three gas portfolios and at least three battery lead parties; a peaker count needs events involving at least three peaker portfolios.

SEIMPPR23's relief side has two peaker portfolios by BMRS lead party (read 2 December 2026): Uniper (Taylors Lane) and Whitetower Energy (Croydon). So the peaker slice (§5.5) and every peaker count in the event audit are computed but not published for SEIMPPR23. It has five gas portfolios with tagged units, so its all-gas results can be.
- **Private:** none. Unlike `dispatch-realisation`, version 1 has no per-company result to share with anyone.
- **Named results:** not in version 1. A later version would need legal review and a right of reply first.

**The licence position, as context.** Two Ofgem licence conditions bear on constraint pricing, and neither covers this case:

- The Transmission Constraint Licence Condition (SLC 20A) covers bids to reduce output in constraint periods. Ofgem's guidance of 10 June 2024 does not apply it to offers.
- The Inflexible Offers Licence Condition (SLC 20B) covers offers, but only from units with long minimum zero times, and is not tied to constraints.

So no constraint-specific condition covers offers on the import side, where SEIMPPR23 sits. Ofgem's update on its TCLC call for input (16 May 2025) confirms that the TCLC does not reach offer prices, and records Ofgem's choice not to consult on extending it to offers or to import-side constraints at that stage. The write-up may say so in one sentence, as context and not as a finding. This reading comes from Ofgem's published guidance and decisions; it is not legal advice.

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
| BMRS: BOD, BOALF with system-action flag, MEL, PN, MDO and MDB, reference data | Offers, acceptances, declarations, units | Checked in `dispatch-realisation`, except BOD and use of the system-action flag. Coverage counted at the scoring run (§8) |
| NESO Day Ahead Constraint Flows and Limits (time field in UK local time, §5.1) | Near-limit periods | Half-hourly day-ahead forecasts of flow and limit for about ten groups at a time; three past years and the current one online. SEIMPPR23 and FLOWSTH cover both windows (codes and dates checked 28 Nov 2026) |
| NESO network diagrams, England and Wales (Oct 2026) and Scotland | Boundary paths and positive flow direction | Read 30 Nov 2026. Boundary lines from vector strokes; substation sides fixed at Gate 0 (`data/reference/substation_sides.csv`) |
| NESO constraint-level skip-rate methodology v1.0 (15 Oct 2026) | Shows NESO maps units to constraints from its Balancing Mechanism constraint definitions | Mapping not published; requested from NESO |
| Grid supply point and location of each unit | Side of boundary | Rules fixed at Gate 0 (§8). UKPN and SSEN registers and LTDS read for grid supply points; NESO GSP–Gnode lookup (2018) for GSP groups |
| NESO boundary definitions (Electricity Ten Year Statement) and TEC register connection sites | Side of smaller boundaries | TEC register read 30 Nov 2026 (sites, plant types, registered MW as reference). 185 built England and Wales sites; 134 on the diagram |
| BMRS fuel type and plant records | Peaker tag | Read 30 Nov 2026. BMRS has no gas-engine type; the tag comes from the register (§5.4) |
| Company ownership evidence | Parent sensitivity | To be graded, as in I4 |
| NESO Constraint Breakdown (daily, by category) | Matrix row 1d; context for Part 2's non-energy confounder | Checked 28 Nov 2026 |
| NESO in-merit files for winter 2024–25 | Cross-check for the event audit's own definition (§5.7) | Checked 30 Nov 2026 by listing the dataset's files: monthly files from December 2024, none for November 2024, so the cross-check covers 1 December 2024 to 31 March 2025. Files up to October 2025 were replaced on 18 November 2025 (`dispatch-realisation` R8); the version read is recorded |
| NESO, Skips Behind Constraints, unit-level and constraint-level files (published 17 Sept 2026) | Row 1b's basis; context for the event audit | Name table fixed at Gate 0 (below), plus the existing text |
| BMRS BOD, BOALF, PN and MEL for winter 2024–25 | Event audit, method window | BOD: every settlement period of 6 Nov 2024 – 31 Mar 2025 has records, by a market-wide count on 2 Dec 2026 (`cmpd.probe bmrs-coverage`), no values. Records by unit are checked at the scoring run |
| BMRS dynamic data (SEL, NDZ, MZT, MNZT and others) and run rates | Event-audit test E2 | MNZT and NDZ endpoints in Elexon's specification (2 Dec 2026); history to check when the method window opens |
| NESO skip-rate datasets | Context only | Published at 30-minute, not 5-minute, resolution |
| Ofgem's end-of-scheme assessment of NESO's BP3 performance (2 Sept 2026) | Context only | Covers April 2025 – March 2026, before GC0166 |
| BSC Sections Q (3.2, 4.1) and T (3.4A) | Basis of BOD levels and prices (§5.3, §5.7) | Read 2 Dec 2026 in Elexon's digital BSC: levels are each pair's own volume above FPN, whole MW; prices to two decimal places. Prices not falling with pair number is from Elexon's simple guide |
| Ofgem TCLC guidance (10 June 2024) and IOLC decision (31 Aug 2023) | Licence context (§10) | Checked 28 Nov 2026; TCLC date rechecked 2 Dec 2026 |
| Ofgem, Update on the TCLC call for input (16 May 2025) | Licence context (§10); matrix row 4c | Read 2 Dec 2026, partly through a summarising fetch; the import-side passage is to be read verbatim before it is quoted |
| NESO Thermal Constraint Costs (daily, by constraint group) | Daily cross-check (§5.1); matrix rows 1a and 3a | Field names, groups and date ranges read 2 Dec 2026; no values. What SEIMP covers asked of NESO |
| Elexon Insights API specification | Matrix row 2e; BMRS fields; the access module's BMRS requests | Read 2 Dec 2026: BOD, BOALF, PN, MELS, MNZT, NDZ, `/data-status/BOD` and the acceptance-price endpoint (`/balancing/settlement/acceptances/all/{settlementDate}/{settlementPeriod}`, which gives each acceptance's pair and price). `soFlag` is a BOALF field but is not defined. Levels are whole MW; their basis is not stated there but is set by the BSC (§5.3) |
| `dispatch-realisation` `DATA_SOURCES.md` and `ASSUMPTIONS.md` (R5a, P4a, R27, I4) | Matrix rows 2a, 2b and 2d | Checked there; cited, not re-derived |
| `LITERATURE.md` | Prior work | Checked 28 Nov 2026; unchecked entries marked PROVISIONAL |
| Offshore landing points (Ofgem OFTO documents, OFTO and developer pages) | Side of offshore wind farms | Read 30 Nov 2026 for 26 farms; Gunfleet Sands and Sheringham Shoal provisional |

## 13. Timeline

| When | Step |
|---|---|
| 28–30 Nov 2026 | Metadata checks; Gate 0 |
| 2 Dec 2026 | Part 1 written from Gate 0 and published (`PART1.md`) |
| 2–4 Dec 2026 | Part 2's definitions committed; event-audit tests fixed; first prediction; method window opened; worked examples, Part 1's addendum; second prediction; bootstrap and known-answer settings fixed |
| Dec 2026 | Registration: tag `v1.0-registered` and Zenodo DOI |
| Dec 2026 – Mar 2027 | Pivotality pipeline, synthetic groups and known-answer tests; Gate 1 |
| After Gate 1, before any confirmatory pull | Freeze, tag and DOI |
| From 1 Apr 2027 | Pull confirmatory and baseline data; coverage check; one scoring run |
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
| 2026-11-30 | v2.1.4: BMRS coverage moves from Gate 0 to the scoring run, under the same 95% rule and the same stopping rule. Gate 0 counts forecast coverage over all half-hours in the baseline window, not over near-limit periods | Gate 0 reads counts only. BMRS has no request that counts records without returning their values, and the access module reads NESO's datasets only. Finding near-limit periods needs flow and limit values. Not adopted: (a), a count-only BMRS reader that never stores, logs or prints a value. Values would still reach the process before the freeze, so the guard would mean "values not kept" rather than "values not requested". `dispatch-realisation` has shown that BMRS serves BOALF, PN, MEL and MDO; BOD's history is still to be confirmed from Elexon's documentation (§5.7, step 1). Cost: a coverage failure is now found only after the freeze. The stopping rule is fixed here, so it cannot be tuned to the result |
| 2026-11-30 | v2.1.4: §6 records SEIMPPR23's 43,784 rows from 21 April 2024 to 28 November 2026, and its days with no rows by window | Counted on 30 November and cited in the handover, but missing from the plan. The plan is the record (`WRITING.md` rule 10) |
| 2026-11-30 | v2.1.5: Gate 0 forecast coverage counted per half-hour, not per day, by a count-only request (`HalfHourCounts`) and `cmpd.probe coverage`. The 95% minimum is held in `config/preregistration.yaml`. Both groups pass: SEIMPPR23 99.31%, FLOWSTH 98.09% | A day's row count cannot tell a complete day from one with one half-hour missing and another doubled. The new request returns timestamps and counts only, and its reply is rejected if it carries any other field |
| 2026-11-30 | Each group's sign convention is fixed from the diagram's arrows alone. Both arrows point into the relief side, so both groups are scored on positive flow. The example period moves to the method window (§5.7, step 7), as an illustration. A contradiction there is resolved from a written source, never from the data | The dataset's description states that the arrows show the positive direction of flow. An example period needs a flow value, which the pre-freeze guard refuses outside an opened method window. `PIPELINE_RULES.md` §9 and `CODING.md` §3.3 already take a sign from a written source only. Not adopted: dropping the example, which loses an early check on a misread arrow; showing it after the freeze, which finds a misreading only when the plan can no longer change |
| 2026-11-30 | Substation sides read from NESO's October 2026 diagram, from the PDF's vector strokes. A substation takes the side of its symbol's centre, never its label. SEIMPPR23: 40 substations inside. FLOWSTH: 117 south | Labels sit wherever there is room: Sutton Bridge's and Market Harborough's lie on the other side of the line from their symbols. Not adopted: treating symbols that touch a line as unassigned, because each one's centre lies clearly on one side |
| 2026-11-30 | Registered capacity in a register is reference data, readable before the freeze through a `REFERENCE` field role and `ReferenceRows`, which refuses any value field | §8's 95% test needs registered MW. Registered capacity is contracted or declared once, not measured or offered in a half-hour, so it cannot reveal an outcome. Value fields stay behind the guard unchanged |
| 2026-11-30 | A grid supply point whose node is not on the diagram takes the side of the GSPs it shares substations with in the DNO's LTDS, when all of those lie on one side; otherwise it is unassigned. Brimsdown is unassigned. Mill Hill, Islington and Lodge Road are inside SEIMPPR23. Biggleswade and North Hyde are outside | The LTDS is the only written source that ties these GSPs to their neighbours. Shared substations are mostly normally-open ties, so the rule is a convention, stated as one. Not adopted: asking NESO first, because the unassigned sensitivity already covers a mixed case |
| 2026-11-30 | The skips-file name table is fixed: 15 names, 11 exact and 4 differing only by separator, with OTHER mapped to no code. A name not in the table stops the run | An explicit table, not fuzzy matching, so a new or renamed constraint is caught rather than guessed |
| 2026-11-30 | Peaker tags come from TEC Plant Type or the DNO register's technology field, through the hand table. BMRS fuel type is a cross-check only | BMRS has no gas-engine fuel type, and 2,546 of 3,160 units carry no fuel type, so BMRS cannot tag peakers by itself |
| 2026-11-30 | Unit assignment as in §8: TEC site, written landing point, DNO grid supply point, off-diagram GSP rule, then GSP group. The 95% test is computed over relief-side plus unassigned MW | Every placement has a written source. The denominator leaves out units placed off the relief side, because they cannot be on it |
| 2026-11-30 | GSP-group rule read as: every GSP that NESO's GSP–Gnode lookup (2018) lists in the group, and that the diagram draws, lies on one side. Off-diagram GSPs in such a group are assumed to share its side, as a convention. `_D` is not used, because the lookup lists Imperial Park in it, taken to be a lookup error. Group-rule placements are carried as a sensitivity. FLOWSTH passes only with this rule (93.83% without) | BMRS gives a unit's GSP group, not its GSP. The lookup is the written source for membership, and only drawn GSPs can be placed on a side. Not adopted: a diagram-only reading, which drops the lookup; a reading over all GSPs, drawn or not, which cannot be tested |
| 2026-11-30 | A transmission unit whose TEC site is not on the diagram takes the side of the nodes drawn around that site, when all agree, flagged as an off-diagram site. Applies to Teesside REP and Wilton (467 MW, north) | Both have built TEC rows at Teesside sites not drawn on the diagram; every Teesside node drawn is north. Placing them north only removes them from the denominator. On its own the rule is not binding: without it, FLOWSTH has 95.03%. It becomes binding if Baglan is also counted as unassigned (93.49%). Not adopted: leaving such units unassigned, although every node drawn near them lies on one side |
| 2026-11-30 | Adopted, unused, non-binding: a unit with no register entry whose BMRS name is the name of a diagram node takes that node's side, flagged as name-only. No unit depends on it after Gate 0's searches | It was needed at first for Baglan Bay (532 MW), now excluded as out of service, and for Bicker Fen and Fiddlers Ferry, now linked to TEC rows not yet built. Kept so that a unit found later with only a name has a stated rule rather than an ad hoc one. Not adopted: dropping the rule, which would leave such a unit unassigned with no better source available; the cost of keeping it is one code path no Gate 0 case exercises |
| 2026-11-30 | Excluded from the Gate 0 MW test, and listed: (a) units that are not generating plant: station demand, station supply, synchronous compensators, and demand units of sites whose generation has its own BM unit; (b) units with no TEC row in any status that a written source shows out of service since before the baseline window. Batteries and pumped storage are never excluded under (a), and none was. The exclusion applies to the Gate 0 MW test only: the units stay in the event-audit data, where a synchronous compensator such as Rassau may explain an action taken for voltage or inertia. FLOWSTH: 636 MW excluded (Baglan Bay 532 MW; Rassau 49 MW; 15 demand units 55 MW). SEIMPPR23: 6.9 MW (Grain synchronous compensator; Dungeness B station demand) | None of these units can raise output on the relief side, so counting them would test the register, not the mapping. Baglan Bay (T_BAGE-1/2) has no TEC row in any status (TEC register, read 30 Nov 2026). Its operator, Baglan Operating Ltd, was placed into Official Receivership (Welsh Government written statement, 24 March 2021). Global Energy Monitor, from ENTSO-E data, shows no output since February 2021 (unit 1) and July 2020 (unit 2) and labels the plant mothballed. Wikipedia says it was demolished, which the other sources do not confirm, so the rule says out of service, not closed. Search limits: the out-of-service search covered Baglan only, the one large unit without a TEC row that was otherwise placed by name. Units placed by a built TEC row were taken as in service. Units placed by a DNO register or the GSP-group rule were not checked for closure; if any are closed, the share is overstated. The not-plant screen scanned all 632 BMRS names for demand, supply, synchronous-compensator and station-transformer wording. Site demand units were picked by hand from unit IDs, after a suffix pattern wrongly caught Keadby and Marchwood. The FLOWSTH pass depends on excluding Baglan: counted as unassigned, FLOWSTH has 94.84%. Sensitivity: demand and synchronous-compensator units counted as unassigned at registered MW give FLOWSTH 96.10% and SEIMPPR23 99.02%, both passes, so their exclusion is not binding. That is not the main treatment, because demand cannot raise output on the relief side. Not adopted: keeping Baglan in the denominator as unassigned, which treats a plant with no grid connection as if its side were unknown |
| 2026-11-30 | Grain's auxiliary GTs (T_GRAI1G, T_GRAI4G; about 60 MW together) are tagged not peakers. TEC lists their project as CCGT; BMRS lists them as OCGT. Resolved to the register, as §5.4 requires | They are auxiliary GTs within the Grain CCGT complex. The stakes are low: about 60 MW, in a portfolio whose 1,404 MW of CCGT is untagged either way. Not adopted: leaving them unresolved, which §5.4 forbids |
| 2026-11-30 | Enfield (T_EECL-1, 444 MW) is bracketed for SEIMPPR23: left out of the Gate 0 shares, and every SEIMPPR23 study result computed with Enfield inside and outside, holding only if it holds in both. With Enfield inside, 99.16% is assigned; outside, 99.11%. Counted as unassigned as a sensitivity, 93.62%, a fail. The bracket is binding for Gate 0 | Brimsdown has no written side, but its side is known to be one of two. Both of those runs pass Gate 0; only treating it as having no side at all fails. Not adopted: holding Gate 0 open until NESO replies; recording a fail |
| 2026-11-30 | Eleven SEIMPPR23 inside units (1,005 MW) added to the hand table after a cross-check against the FLOWSTH table: Thurrock T_THUPG-1/2/3 (450 MW), Sheaf BESS (249 MW), Cleve Hill batteries T_CLVHB-1 to 4 (150 MW), Richborough Energy Park 1 and 2 (100 MW), Bulphan Fen battery (57 MW). Thurrock's T_THUPG units take the same peaker treatment as T_THURB (untagged: gas mixed with storage; counted in the all-gas metric). SEIMPPR23 rose to 96.04% assigned | The SEIMPPR23 table was drawn up before customer-name matching was added for FLOWSTH, so it missed units whose BMRS name does not match a TEC project. The TEC project 'Thurrock Power Station' has 750 MW cumulative, which equals T_THURB (300) plus T_THUPG (450). The T_THUPG link is provisional; its side is firm, because both candidate projects are at Tilbury 275kV. The step for later gates: build every group's candidate list from the full set of BM units, never from one group's table |
| 2026-11-30 | Gunfleet Sands (T_GNFSW-1/2, 172 MW) placed south of FLOWSTH and outside SEIMPPR23, provisionally. It lands on UKPN's 132kV network at Clacton (tinv.com OFTO page), and Clacton Grid 132kV is under GSP Bramford (UKPN LTDS Table 1). Power-technology and Wikipedia name the farm's substation Cooks Green | Both names are in the Clacton area of UKPN's EPN licence area, and every EPN GSP is south of FLOWSTH. Bramford is outside SEIMPPR23. Provisional because the sources name the substation differently. Counted as unassigned, FLOWSTH has 95.88%; with Sheringham Shoal also unassigned, 94.89% |
| 2026-11-30 | East Anglia Three (T_EACWO-1/2, 680 MW) is south of FLOWSTH, at Bramford. The link is by lead party: BMRS lead party East Anglia Three Ltd is the TEC customer for project 'East Anglia Three'. The landing point comes from East Suffolk Council's EA1/EA3 page | The FLOWSTH pass depends on this placement: counted as unassigned, FLOWSTH has 94.29%. The council page is a written source but not a register. NESO's TEC row names only the offshore platform. A stronger source, such as the DCO or an OFTO document, would firm it up |
| 2026-11-30 | A distribution unit whose site postcode comes from a written source takes the GSP of any DNO register entry at the same full postcode. The postcode, not the asset, gives the GSP. Entries at that postcode under different GSPs leave the unit unassigned. A capacity mismatch is flagged `PROVISIONAL: ASSET MISMATCH`, and the GSP stands. A match on the postcode district alone needs every register entry in the district under one GSP, and is flagged `PROVISIONAL: POSTCODE DISTRICT`. Applied to five SEIMPPR23 batteries whose sites come from asset records (Vitreous Labs), the Capacity Market register and Open Infrastructure Map. Dollymans (102 MW): outside, at Rayleigh, firm (exact postcode; register 99.8 MW). Hutton (49 MW): inside, at Warley, asset mismatch (the one entry at CM13 1BZ is 10 MW). Thame Road (49.5 MW): outside, at Amersham, asset mismatch (the one entry at HP17 8NE is 36 MW). Flitwick (40 MW): outside, at Sundon, postcode district (all 8 entries in MK45 under Sundon). Gerrards Cross (20 MW): no register entry at its postcode, so it gets no GSP. For FLOWSTH it takes its GSP group's side (`_H`, south) under the group rule. For SEIMPPR23 it is unassigned, because no GSP group lies wholly on one side of SEIMPPR23 | The five batteries are the units the event audit asks about: a battery near a gas peaker that ran. Placing them now avoids a second mapping later. A postcode is an exact key for the GSP, though not for the asset at that postcode; a postcode district can straddle two GSPs, so it is provisional. All five are batteries, so they stay in the denominator and carry no peaker tag. The rule is not binding: without it, SEIMPPR23 has 96.04% and FLOWSTH keeps 96.42% through the group rule. Sensitivity: the provisional placements counted as unassigned give SEIMPPR23 97.32% and FLOWSTH 95.98%. Not adopted: dropping the rule, which leaves units with known sites unplaced for the event audit; waiting for SSEN's and NGED's registers |
| 2026-11-30 | Fixed in the FLOWSTH hand table: a fallback placed units north when every TEC row sharing a name word with the unit was hosted in Scotland. It now applies only to units with no BMRS GSP group, and only through a TEC project confirmed by hand (137 units, all Scottish; the SSE hydro cascades link through TEC rows 'part of the <X> Cascade'). GSP groups are read per unit, not per station | The old fallback was a word match, against the no-fuzzy-matching rule. It placed Gerrards Cross (Buckinghamshire) and Wolverhampton West (Midlands) north, and Viking (North East) by a Shetland wind farm. After the fix, Gerrards Cross is south by the group rule, Wolverhampton West (56 MW) is unassigned, and Viking is north by the group rule. E_ARNKB-2 was read with its sibling's group (`_E`); its own is `_A` |
| 2026-11-30 | Both hand tables carry `side_source`, the source of the side, separate from `source`, the source of the site. They also carry `site` and `quality_flag`, from a fixed list: FIRM, PROVISIONAL with its reason, GROUP RULE, OFF-DIAGRAM SITE, NAME ONLY, NO SIDE with its reason (a known site that gets no side), NO MATCH, BRACKETED, EXCLUDED | The site and its side often come from different sources: a register gives the site, and the diagram gives the side. With thin margins, each placement's confidence must be auditable from the table alone |
| 2026-11-30 | v2.1.6: Gate 0's unit-assignment figures are recomputed by `cmpd.probe unit-assignment` from the committed hand tables. Two sensitivity figures are corrected. Provisional landing points as unassigned: 94.28% for FLOWSTH, not 94.89%, because Robin Rigg (205 MW, north, provisional) was left out by hand. Postcode placements as unassigned: 97.32% for SEIMPPR23, not 98.47%, because a refused placement counts as unassigned whichever side it was on, as every other sensitivity counts it; Flitwick and Thame Road are outside SEIMPPR23, so refusing them adds 89.5 MW to its denominator. Both results are unchanged: the first still fails, and the second still passes. A duplicate row for T_WLNYO-4 (north, 330 MW), copied from BMRS, is removed from the FLOWSTH hand table; it was off the relief side, so no share changes | The figures were computed by hand-written scripts outside the repository. A single command applies one rule to every sensitivity, so a hand selection can no longer drift from the rule. Not adopted: keeping the Hutton-only figure, which would treat the SEIMPPR23 postcode sensitivity differently from FLOWSTH's off-diagram and group-rule sensitivities, both of which move units off the relief side into the denominator |
| 2026-11-30 | v2.1.7: East Anglia Three (T_EACWO-1/2, 680 MW) is placed FIRM at Bramford, south of FLOWSTH. The source is the Secretary of State's decision letter on the East Anglia THREE Development Consent Order (EN010056, 7 August 2017). Paragraph 1.3 places its onshore substations adjacent to the existing National Grid substation at Bramford, and paragraph 5.12 refers to the agreed National Grid connection at Bramford. Iberdrola's East Anglia THREE page (September 2026) also names Bramford. The East Suffolk Council page is no longer the source. FLOWSTH's binding judgments are now the GSP-group rule and the Baglan Bay exclusion | A decision letter on a made Order is a primary consenting document, and the developer's current page agrees with it. The link from BM unit to project is unchanged: BMRS lead party East Anglia Three Ltd is the TEC customer for project 'East Anglia Three'. Not checked: the grid voltage, and Schedule 1 of the Order, which could not be read |
| 2026-11-30 | v2.1.8: units placed from NGED's Embedded Capacity Register (August 2026) and SSEN's (November 2026, 1 MW and over). FLOWSTH: Derwent (218 MW) and Trafalgar Park (14 MW), whose TEC site Willington 132kV is listed by NGED as a grid supply point, are placed north (WILLINGTON EAST). Corby (240 MW) is placed south and Fort Dunlop (99 MW) north, provisionally: NGED lists Corby 33kV under Grendon and Dunlop 33/6.6kV under Berkswell, while the TEC sites are at 132kV. Both groups: Holes Bay and Hawkers Hill (Mannington), Farnham BESS (Wrecclesham, under Bramley (Flee)) and Gerrards Cross (Iver 132kV, two SSEN entries) are placed outside SEIMPPR23 and south of FLOWSTH from SSEN's entries, replacing NO SIDE, NO MATCH and GROUP RULE. A new rule places a TEC site through the DNO substation the register names, and a new sensitivity refuses the lower-voltage links. SEIMPPR23 rises to 100.00% (margin about 395 MW), FLOWSTH to 98.19% (about 1,060 MW). Baglan Bay and the GSP-group rule no longer decide FLOWSTH's pass alone | Each placement is a hand link from a TEC project or asset record to a named register entry, checked against capacity, voltage and location; no name matching across registers. Still unassigned in FLOWSTH, 18 units and 573 MW: in NGED's area, Sudmeadow (Port Ham GSP, off the diagram; NGED's LTDS not read), Berkeley BESS (Severn Connection Node A, not in NGED's register), Derby, Wolverhampton West BESS and two units with no register entry (Wolverhampton West's name matches a substation under Penn, which is not used); two units in Merseyside & North Wales, a group not used; and nine transmission units with no TEC match. Not adopted: placing Wolverhampton West by that name |
| 2026-12-02 | v2.1.9: matrix revised for Part 1, after review. (1) A grade says whether a public source can establish the fact; record coverage is a separate column. (2) Bounded needs a proxy whose direction of bias a source establishes; otherwise the row is Unanswerable and the proxy is named. (3) Row 1a: Bounded → Unanswerable, proxy the day-ahead forecast. (4) Row 2d: Bounded → Unanswerable, proxies lead party and parent company. (5) Row 3a: "Unanswerable; proxy only" → Unanswerable, proxy R named in the basis. (6) Old row 4b split: 4b structure and 4c conduct, both Unanswerable; 4b names Part 2's pivotal share as its proxy. (7) Row 2e added: offers and acceptances, Answerable (PROVISIONAL until BOD is checked against Elexon's documentation), coverage checked at the scoring run. (8) Gate 0 counts entered in rows 1a and 1b, with SEIMPPR23's figure shown with Enfield bracketed and unassigned. Rows 1b, 1c, 1d, 2a, 2b, 2c, 3b and 4a keep their grades | Review of 2 Dec 2026, checked against §3.2 and adopted. No source establishes which way the day-ahead forecast errs. For row 2d, lead-party data establish only the grouping by lead party, not ownership or control: the grouping can split one owner's units or pool several owners under one optimiser, so the bias can run either way. Old 4b held two grades in one row, and its structural part rests on rows 1a and 3a, so it cannot be Bounded. The matrix had no Answerable row, though BMRS publishes offers and acceptances. Rows 2a, 2b, 2d and 3b checked against `dispatch-realisation` `ASSUMPTIONS.md` and `DATA_SOURCES.md` on 2 Dec 2026 |
| 2026-12-02 | Part 1 draft revised after a second review. Taken: the note states that "pivotal" is the quantity test of §5.5 and narrower than market power in general; row 3a names effects that push R below and above need; §7 states that Part 2 treats all relief-side MWh as equally effective (§9); row 2e states in advance that a coverage shortfall changes the coverage column, not the grade, and is handled by §8 item 6; row 4c is cut to the one context sentence §10 allows, with a Competition Act caveat; §6 names NESO's state-of-energy series as a disclosure for row 2a. Not taken: downgrading 2e to Bounded (Bounded is not a coverage grade, §3.2); a stated direction for the bias from relief factors, from R, or from lead-party grouping (no source establishes any of them, §3.2); a price-gap sensitivity in Part 2 (prices are out of version 1's scope, §4) | Review points checked against §§3–5, 8–10 and the draft (`WRITING.md` rule 20) |
| 2026-12-02 | Part 1 draft revised after a third review. Taken: the note states that every offer counts in the pivotality test however high its price (§5.3, §5.5), which makes the test less likely to find a portfolio pivotal; row 1a records that a missing forecast row might mean NESO did not expect the group to be active, asked of NESO on 30 Nov 2026 (§5.1); §7 notes that V1 may overstate battery supply, citing NESO's trial as PROVISIONAL. Not taken: a separate "price-induced rationing" mechanism for row 3a (NESO must keep flows within the limit, so relief it does not buy in the BM comes by routes R does not count, which the draft already names, including NESO turning to them when offers are expensive); "coverage pending" in row 2e's grade cell (the coverage column already says so); upgrading row 1a on missing rows (even a documented omission rule describes NESO's forecast, not actual flows) | Review points checked against §§3, 5.1, 5.3, 5.5 and `dispatch-realisation` (`WRITING.md` rule 20). The trial finding behind §2's "declarations overstated" appears in `dispatch-realisation`'s README but has no ledger ID |
| 2026-12-02 | Part 1 draft revised after a fourth review. Taken: row 2b's direction now rests on M12 and R31 (a contract can only reduce what a battery can give the BM), and the basis says R27 is a linkage failure, not evidence of contracts; the note says the offer-counting asymmetry belongs to that choice alone, and that no Part 2 result is robust to every choice; row 1d notes that BMRS dynamic data show inflexibility but not NESO's reason. Not taken: "a positive finding is robust to the definition" (V0 pushes towards pivotality, and rows 1a, 1c and 3a push in no known direction); a change to row 1a for anticipated dispatch (NESO's dataset description says the forecast leaves out expected relief actions from 22 April 2024, §5.1); downgrading 2b (its direction is sourced, from M12 and R31 rather than R27) | Review points checked against §§3, 5.1, 5.3, 9 and `dispatch-realisation` R27, R29, R31, M12, I13 (`WRITING.md` rule 20) |
| 2026-12-02 | v2.1.10, after Part 1's source checks. (1) NESO's Thermal Constraint Costs, which give outturn daily cost by constraint group including SEIMP, are recorded in the matrix (rows 1a, 3a), §4 and §5.1, and added to Part 2 as a daily cross-check on SEIMPPR23's near-limit periods, fixed here before any cost value is read; only whether a day's cost is above zero is used. Row 1a becomes Unanswerable (PROVISIONAL) until NESO says whether SEIMP covers SEIMPPR23's boundary; if it does, 1a rises to Bounded for SEIMPPR23 at daily resolution. (2) Row 2e loses PROVISIONAL: Elexon's API specification gives the BOD and BOALF fields. `soFlag` is not defined there, which bears on R (row 3a), not on 2e. (3) Row 4a loses PROVISIONAL after a recorded search. (4) Row 4c and §10 cite Ofgem's TCLC update of 16 May 2025. (5) §8 corrected: BMRS can count records without values, but only market-wide. (6) §6 records what was read on 2 Dec 2026 | Andy chose option A on 2 Dec 2026: record the cost data and add a daily cross-check. The data are the only public outturn link between actions and a named constraint. Deciding their use before any value is read keeps the pre-freeze rule. The other changes follow from the checks themselves |
| 2026-12-02 | v2.1.11: the event audit (§5.7) pinned down before its tests are fixed. (1) The accepted unit *p* is any gas unit, not only a peaker; peaker events are a subset, published only where §10 allows. (2) *p*'s acceptance must carry the system-action flag, as R does; unflagged acceptances are a sensitivity. (3) A passed-over battery has no acceptance of any kind in *t*; batteries instructed the other way are counted apart, and passed-over batteries are split by the sign of their PN. (4) The unit of count is (*t*, *p*); the headline count needs one battery with all of E1–E4 ruled out, with a pooled result beside it. (5) E1 uses the battery's lowest offer price and *p*'s accepted prices from Elexon. (6) E2's NDZ clause is replaced by "instructed before the battery's gate closure". (7) E3 and E4 compare with *p*'s energy in *t*; E4's whole-acceptance comparison is a second result. (8) E7's day mark is GB-wide, cost above zero. (9) Tolerances: 0.5 MWh from whole-MW rounding; £0.01/MWh, PROVISIONAL. (10) The basis of BOD levels is an open check before step 3. (11) §10 records that SEIMPPR23 has two peaker portfolios. (12) Step 1 done: BOD is served for every settlement period of the method window | The Gate 0 hand table showed three peaker units at two sites behind SEIMPPR23, and BMRS lead parties (2 Dec 2026) confirmed two peaker portfolios, below §10's three; Andy chose option A on 2 Dec 2026. Points (2)–(9) were recommended in a design note and checked against an outside review (`WRITING.md` rule 20). Taken from the review: splitting by PN, and stating the rule from batteries to events, which exposed that separate batteries could rule out separate explanations. Not taken: MNZT for units already running (MNZT applies from zero, per Elexon's definition); a submission-time clause (BOD carries no submission time); E3 in MW (headroom is MWh, §5.3); E7 by constraint (the Constraint Breakdown is GB-wide); three-decimal MW tolerances (levels are whole MW). Andy agreed on 2 Dec 2026. No value was read |
| 2026-12-02 | v2.1.12: the basis of BOD levels settled before step 3 (§5.7). Offer headroom (§5.3) is the sum of the offer pairs' levels, capped at MEL − PN and floored at zero, replacing min(highest offered level, MEL) − PN. PN means the final physical notification. E1's lowest offer price is pair +1's. The price tolerance of £0.01/MWh loses PROVISIONAL | BSC Section T 3.4A.1 sets each pair's upper range at FPN plus the sum of pair levels 1 to *n*, so a level is the pair's own volume above FPN. Section Q 4.1.3 gives levels in whole MW, constant over the period, and prices to two decimal places; Elexon's simple guide to Section Q says prices may not fall with pair number; that clause of the legal text was not read. The old formula treated a level as absolute output and would have given zero headroom to most units with a PN above their offer level. No value was read |
| 2026-12-02 | §5.7 step 3 done: Part 2's definitions (§5.1–5.6, v2.1.12) committed to `config/preregistration.yaml` as the `definitions` block in commit fe457e6, with `cmpd.definitions` to load and check them. Gate 0's mapping rules were already in the `gate0` block. The bootstrap's replicates and seed are left null and listed as pending, to be fixed before Gate 1 (§7) | §5.7 step 3 requires the commit to be named here. No value in the method-development window had been read |
| 2026-12-02 | v2.1.13, §5.7 step 4 done: the event definition, tests E1–E8, the rule from batteries to events, the tolerances and §10's event-audit thresholds committed to the config as the `event_audit` block, checked by `cmpd.definitions`. Each rule is §5.7's as of v2.1.12; nothing in it changed | Fixing the tests before the first prediction (step 5) and before the window opens (step 6) keeps the method window from shaping them. No value in the method-development window had been read |
| 2026-12-02 | v2.1.14: the event audit defines a battery as a unit whose register entry lists storage and no gas plant. Units listing both, Thurrock's six, are neither the gas unit nor a battery in the main count; they are listed, and a sensitivity counts them as gas units. Written into the config's `event_audit` block | The PLAN had no battery rule, found while drafting the first prediction. Thurrock's register entry lists gas reciprocating engines and storage for all six units, and names cannot decide which is which (§5.4, `PIPELINE_RULES.md` §9). Andy chose this option on 2 Dec 2026. No value in the method window had been read |
| 2026-12-02 | v2.1.15: (1) §5.7's pooled result also needs E2 ruled out; E2 is the same for every battery in *t*. (2) Step 5 defines the prediction: central value and 90% prediction interval, derived from three staged scenarios with sourced assumptions | (1) The pooled rule as written in v2.1.11 left out E2, so it could count an event as unexplained while E2 stood; an omission, found when checking the prediction's ordering constraints. (2) Andy's request of 2 Dec 2026, so that the numbers are predictions from explicit assumptions, not unexplained guesses. No value in the method window had been read |
| 2026-12-03 | v2.1.16: (1) §5.7's battery rule covers two cases v2.1.14 left open. A register entry listing storage with PV and no gas counts as a battery, with a sensitivity leaving out every unit whose entry lists PV; a unit with no plant type is neither *p* nor *b*, listed, with a sensitivity counting it as a battery where a written source says storage. SEIMPPR23's relief side then has 20 batteries. (2) Step 5: the prediction's figures are labelled elicited, with a subjective 90% interval; the interval applies to derived counts; headline and pooled shares come from a chain of shares; and an information rule states which sources the prediction may use | (1) Filling the prediction's facts on 3 Dec 2026 showed that Cleve Hill's and Bulphan Fen's register entries list storage and PV, so the rule takes in three solar units, and that Hutton has no plant type. The register cannot separate solar from storage units and units are never tagged by name. Andy chose to count all 20 with a sensitivity on 3 Dec 2026. (2) An outside review of Andy's draft prediction. Taken: the elicited label; low and high set on the counts, since four stages each at its own 5% tail give a far rarer story than 1 in 20; headline and pooled derived jointly; historical fleet counts filled. Not taken: treating the prediction as invalid because it is written after the window (blindness rests on no window value read, and §6's sources are allowed at any date); replacing assumed rates with rates measured in the window, which would make the prediction a description of the window; those measurements inform the second prediction (step 8). No value in the method window had been read |
| 2026-12-03 | v2.1.17, §5.7 steps 5 and 6 done. (1) The first prediction is committed (2188e11). (2) Step 5's central value is described as one coherent central scenario, roughly the median count, not the expected value. (3) §6 records the method window's forecast coverage, 92.19%. (4) `method_development.enabled` is set to true, opening value reads for 6 November 2024 to 31 March 2025 only | (1)–(2) Steps 1–5 are committed, which step 6 requires. In the prediction the first three stages rise and fall together and counts are their product, so the mean count lies above the central scenario's count; calling it the expected value was wrong, a point from an outside review of the prediction. The change is to wording only, made before any value in the window is read. (3) Counted on 2 December 2026 by `cmpd.probe coverage`, timestamps only. (4) Andy's plan of 2 December 2026: open the window once the prediction is committed. No value in the method window had been read |
| 2026-12-03 | v2.1.18, §5.7 step 7 run. (1) The event audit ran on the method window: 154 events, 1 unexplained by the headline rule and 1 by the pooled rule, with Enfield inside (`WORKED_EXAMPLES.md`). (2) Fixed in the code before these counts: MEL is read as known at each instant; an unknown input gives "cannot be tested" in the headline and pooled results; E2 finds *p*'s rise from zero on its instructed level, looking back up to 24 hours. (3) The highest-numbered acceptance still sets *p*'s level; a labelled run counts energy while any flagged acceptance covers the instant. (4) Kept: the forecast time field is the half-hour's start (PROVISIONAL), and energy is integrated in 10-second steps. (5) A pair whose gas energy in *t* is below the 0.5 MWh energy tolerance is reported apart and is not an event | (1)–(2) Four events checked by hand on 3 December 2026 showed MEL missing at 34–43% of instants, unknown headroom counted as zero in the pooled rule, and Damhead Creek rising afresh each half-hour on back-to-back acceptances. (3) Enfield on 4 March 2025 is a headline event only because unflagged acceptances replaced flagged ones after two minutes; Andy chose the BSC rule with a labelled run on 3 December 2026. (4) Nothing seen contradicts either choice. (5) Three pairs had gas energy below 0.5 MWh, one of them a headline event (Sevington, 19 February 2025, 0.18 MWh); Andy chose to report such pairs apart on 3 December 2026. These are method changes made with the method window's values read, as step 7 allows; none changes §5.1–5.6 or Gate 0's mapping rules |
| 2026-12-03 | v2.1.19: E7's day mark built for the method window. (1) The source is NESO's Constraint Breakdown file for April 2024 to March 2025 (resource 748557ef). (2) A day is marked when any of three daily costs is above zero: reducing largest loss and increasing system inertia, which NESO groups as inertia, and voltage constraints. (3) A day with a missing cost is left out, never read as zero. (4) Each event is counted on the UK local day of *t*; E7 stays "cannot be tested" | Step 7 had left E7 not computed. NESO's field descriptions put reducing largest loss under inertia, so both inertia categories count. Field names and descriptions were read on 3 December 2026 through NESO's API with no rows returned; values are read only inside the open method window |
| 2026-12-04 | v2.1.20, §5.7 step 8: the second prediction is written. (1) Lessons that carry over from the method window are kept: gas energy per event (median 149 MWh), units per qualifying half-hour (2.1), E2 untestable for want of MNZT (0.38), E1 near 0.70 and the E7 day mark on most event days (0.85). (2) The near-limit share is set near the method window's 0.031, at 0.035, not its old 0.10. (3) E3 is rebuilt from the 2026–27 fleet: six relief-side batteries, none above 52 MW, ran before the window, and Sheaf (249 MW) is expected to reach full capacity in late November 2026. Sheaf slips in the low scenario, offers from about December in the central one and from late November in the high one. (4) E4 uses MDO, a new test, so the method window's E4 is not carried over. (5) §6 records the reads for steps 7 and 8, corrects `dispatch-realisation`'s PN and BOALF dates, and records Sheaf's status line as seen from the confirmatory window | Step 8 requires the second prediction to say what the method window taught. Two outside reviews were checked (`WRITING.md` rule 20). From the review of step 7's results, 3 December 2026: taken, keeping the first prediction as committed, describing the result as method-sensitive, and the lessons on near-limit, E1, E3 and E2's untestable share. Added to it: the headline result also needs Enfield counted inside (0 with Enfield outside), so it is reported as 1, up to 3 with untestable events, and 0 to 2 across runs. Not taken: calling the acceptance rule disputed (it is the BSC's rule), and carrying near-limit and E3 over mechanically (one depends on the winter, the other on a changed fleet). From the review of the draft, 4 December 2026: taken, stating that the big-enough link is conditional on E2 and E1 being ruled out, and that Sheaf's 44% size coverage is a ceiling on another denominator, not support for the values. Not taken: its pooled sensitivities (0.9 and 3.0 events per point), since the pooled share has its own link and moves by 0.6 and 4.2 events per point, as the headline does. Andy accepted the numbers on 4 December 2026. No value from 6 November 2026 on was used |
| 2026-12-04 | v2.1.21: the bootstrap and the known-answer runs are fixed before Gate 1. (1) §5.5's intervals use 10,000 replicates and seed 20261204. Days are drawn from the whole window with replacement; shares are pooled ratios; bounds are percentiles; one set of draws serves every view, metric, slice and Enfield run; empty denominators are counted. (2) A sensitivity draws circular 7-day blocks. (3) §7's 100 runs per synthetic group use seed 20261205, one child stream per run. (4) The config's `definitions` block (now plan version 2.1.21) and a new `known_answer` block hold these; `cmpd.definitions` checks them and no longer lists them as pending. Andy chose this on 4 December 2026 | §7 requires settings and seeds before the first run, and the freeze needs them. At 10,000 replicates a percentile bound moves by about 1.4% of the interval's half-width from seed to seed, against about 4% at 1,000, for a roughly normal bootstrap distribution. Each replicate reweights per-day counts, so the cost is small. The seed is the date it was fixed: any integer serves, and a rule written down before any result rules out choosing one for its result. Shared draws keep chance from blurring the comparison between views. Single-day draws cover likeness within a day only; outages and cold spells can make neighbouring days alike, so 7-day blocks are reported beside them. No value in any plan window had been read |
| 2026-12-04 | v2.1.22: registration added before Gate 1 (§8, item 4), and the plan tidied for it. (1) After items 1–3, the plan is tagged `v1.0-registered` with a Zenodo DOI; the config stays unfrozen and the guard stays on; the freeze follows Gate 1 as before. (2) The confirmatory window's days are refused until 1 April 2027 even after the freeze (§6, §8 item 6); `cmpd.access` enforces it. (3) `Limit_MW`'s sign is settled as positive, from the example period in `WORKED_EXAMPLES.md` §4. (4) A rule left open to NESO's reply stays as written if the reply comes after the freeze, and the reply is reported. (5) §13 records the dates the steps were done; README and LITERATURE.md state their status. §8's items from Gate 1 on are renumbered | §8 put Gate 1 before the freeze, and Gate 1 needs the pivotality pipeline and the synthetic groups, which are not yet built. The confirmatory window opened on 6 November 2026. A DOI now fixes the rules and the second prediction in time, without freezing code that Gate 1 may still change. Without (2), tagging the freeze would let any run read a window still in progress. §5.1 made the limit's sign PROVISIONAL until the example period, which showed positive limits for both groups on 4 March 2025. Andy chose registration before Gate 1 on 4 December 2026. No value in any plan window had been read |
| 2026-12-04 | §8 item 4 done: the plan at v2.1.22 (commit 5ab508d) is tagged `v1.0-registered` and released on GitHub; Zenodo gave the release DOI 10.5281/zenodo.24844853. Its DOI is added to the status lines of this plan and the README. The plan's rules are unchanged | Item 4 requires the tag and DOI before Gate 1, and a change after registration to be logged. This row and the DOI in the status lines are the only changes since the tag |
