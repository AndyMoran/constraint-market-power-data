# What Public Data Can and Cannot Show About Gas Market Power Behind GB Constraints

## Part 1: the answerability note

*2 December 2026. Grades match `PLAN.md` v2.1.10 §3.3. Rows marked PROVISIONAL are revised when the named check is done, by a logged change in `PLAN.md` §14.*

For: an analyst, regulator or journalist who has not read the project's plan and wants to know whether a claim of gas market power behind a GB transmission constraint can rest on public data.

---

## 1. The finding

**Public data cannot settle whether any gas generator holds market power behind a GB transmission constraint, in either direction.** Of the fourteen questions a claim would have to answer, public data establish one, bound four, and leave nine unanswerable.

Public data can say what each unit offered to NESO, the system operator, and which offers it accepted. They can bound which units sit behind a constraint, how much battery capacity is tied up in other contracts, what interconnectors could add, and how much of NESO's daily activity served voltage and inertia.

They cannot say when a constraint actually bound, beyond a daily cost record for one group, how much relief NESO needed, how strongly each unit would relieve the limit, how much energy each battery held, who controls each unit's dispatch, or what each gas unit's energy cost. Most of the missing data are held by NESO. Cost data are held by the generators' owners, and Ofgem can require them.

These counts describe data. They are not a verdict on any company, and an unanswerable row does not mean that anyone has market power. It means that public data cannot show it either way.

## 2. The question, from the ground up

**Before anyone can say that a gas generator holds market power behind a GB transmission constraint, four things must be known. This note asks which of them public data can establish.**

Start with the network. Great Britain's transmission system carries power from where it is made to where it is used. Some routes have a limit: a boundary across which only so much power can flow before lines overheat or voltages leave their safe range. That limit is a **constraint**. NESO, the National Energy System Operator, keeps flows within it.

When flow into an area nears its limit, NESO cannot simply send in more power from outside. It must find the power inside the boundary. It does so through the **Balancing Mechanism**: each generator submits offers to raise its output, at a price, and NESO accepts the offers it needs. The units that can help are those on the **relief side** of the boundary, the side that must raise output.

Now picture the claim. Someone says that a gas plant inside the London import boundary could name its price, because NESO had nowhere else to turn. In the language of market monitoring, the plant's owner was **pivotal**: without its units, the energy the rest of the relief side offered could not cover what NESO needed. A pivotal owner can ask a high price however many rivals it has, because NESO must accept at least some of its offer.

To check that claim, you would need four things. Each maps to rows of the matrix in section 4.

| What you need to know | Matrix rows |
|---|---|
| 1. When the constraint bound, which units could relieve it, and how strongly each would | 1a–1d, network |
| 2. How much the other units could really supply | 2a–2e, supply |
| 3. How much relief NESO needed | 3a–3b, requirement |
| 4. What the gas plant's energy cost to produce | 4a, cost |

Rows 4b and 4c are the claim itself: first the structure (was one owner pivotal?), then the conduct (did it use that position?).

If public data cannot supply any one of the four, no claim of this kind can rest on public data, however careful the method. That holds for a claim that a company has market power, and equally for a claim that it has none.

The evidence for this note comes from two of NESO's constraint groups. **SEIMPPR23** is an import constraint around London and the South East; its relief side lies inside the boundary. **FLOWSTH** is a boundary running across England, whose relief side covers most of southern England and Wales. The first is where a claim of local market power is most plausible. The second is so large that it serves as a check: a method that finds one owner pivotal across half the country is broken.

## 3. What a grade means

**A grade answers one question: can a public source establish this fact, for these two groups, by a stated method?** The three grades were defined before any was assigned:

- **Answerable:** a public source establishes it directly.
- **Bounded:** a public source gives an upper or lower limit, or a proxy whose direction of error a source establishes.
- **Unanswerable:** no public source establishes it or bounds it usefully.

A **proxy** is a public figure that stands in for the fact. A proxy counts as a bound only when a source shows which way it errs. A count of accepted actions that is known to overstate need is a bound; one that could err either way is not. Where no source gives the direction, the row is Unanswerable and its proxy is named.

**A grade is not a coverage figure.** "Answerable" means a public source records the fact, not that it holds a record for every unit and half-hour. Coverage has its own column in the matrix. It gives the share that the project's data-feasibility check, Gate 0, counted on 30 November 2026, or says that coverage is checked later.

**No value was read.** Grades rest on source documents and on counts made without reading any flow, limit, offer or gas unit value. Gate 0 counted, for example, how many half-hours have a forecast row. It never looked at what the row said. The note therefore cannot have been shaped by what the data show about any company.

A grade or basis not yet checked against its source is marked **PROVISIONAL**, with the check named. Some rows rest on findings of this project's sister, `dispatch-realisation`, which studied battery declarations under the GC0166 grid-code change. Those rows cite its ledger by ID, such as R27, and take its findings as given.

## 4. The matrix

Grades as of 2 December 2026. Coverage figures are for the baseline winter, 6 November 2025 to 31 March 2026.

| # | Prerequisite | Grade | Coverage | Who holds the missing data |
|---|---|---|---|---|
| **Network** | | | | |
| 1a | When a constraint bound | Unanswerable (PROVISIONAL) | One forecast row in 99.31% (SEIMPPR23) and 98.09% (FLOWSTH) of half-hours | NESO |
| 1b | Which units sit on the relief side | Bounded | SEIMPPR23 100.00% of candidate MW, or 94.41% if Enfield is unassigned; FLOWSTH 98.19% | NESO |
| 1c | How strongly each unit relieves the limit | Unanswerable (PROVISIONAL) | — | NESO |
| 1d | Whether gas was needed for voltage, inertia or long runs | Bounded | Not counted | NESO |
| **Supply** | | | | |
| 2a | Energy each battery could deliver | Unanswerable | — | Battery operators; NESO uses their declarations as submitted |
| 2b | Capacity already committed to reserve or response | Bounded | — | NESO |
| 2c | What interconnectors could offer | Bounded | — | Structural; no one holds it |
| 2d | Who controls each unit's dispatch | Unanswerable | — | Owners and optimisers |
| 2e | What each unit offered, and which offers NESO accepted | Answerable | Not yet counted by unit; checked at the scoring run | — |
| **Requirement** | | | | |
| 3a | How much relief each constraint needed | Unanswerable | — | NESO |
| 3b | Why a battery was skipped | Unanswerable | — | NESO |
| **Cost, structure and conduct** | | | | |
| 4a | Each gas unit's marginal and opportunity cost | Unanswerable at unit level | — | Owners; Ofgem can require it |
| 4b | Structure: whether one portfolio was pivotal | Unanswerable | — | Follows rows 1a, 1c, 2d and 3a |
| 4c | Conduct: whether a portfolio's owner used that position | Unanswerable | — | Owners; Ofgem in an investigation |

A **portfolio** is the set of units controlled by one company.

## 5. The evidence, row by row

### Network: when, which units, and how strongly

**1a. When a constraint bound: Unanswerable (PROVISIONAL).** NESO publishes no actual half-hourly flows by constraint; seven searches of its Data Portal on 2 December 2026 found none. It publishes a day-ahead forecast of each group's flow and limit, made the day before. That forecast is the proxy. It leaves out the relief actions NESO expects to take. But it can miss in either direction on the day, as wind and demand turn out, and no source establishes which way it errs. So it does not bound the fact.

One NESO dataset comes close, at daily resolution. Its Thermal Constraint Costs give the outturn cost of thermal constraints by day and constraint group. One group is SEIMP, South East import; FLOWSTH has no group. A day with no SEIMP cost is NESO's own record that it took no thermal action for that group that day. If SEIMP is SEIMPPR23's boundary, that bounds when SEIMPPR23 bound, and the row rises to Bounded for SEIMPPR23. NESO has been asked; the grade is PROVISIONAL until it answers. Only the dataset's field names, groups and dates were read, not its costs.

The proxy itself is nearly complete. Gate 0 counted forecast rows over every half-hour of the baseline winter: 7,006 half-hours, being 146 days less two half-hours lost to the spring clock change.

- SEIMPPR23 has exactly one row in 6,958 (99.31%). The other 48 half-hours are 16 November 2025, a day with no rows.
- FLOWSTH has exactly one row in 6,872 (98.09%). The other 134 are 10 and 14 December 2025 and 00:00 to 18:30 on 26 March 2026, all with no rows.
- No half-hour has more than one row.

A half-hour with no row is treated as missing data. It is excluded from every denominator and listed with its reason, never filled. A missing row might instead mean that NESO did not expect the group to be active that day; NESO's documentation does not say so, and the question was put to NESO on 30 November 2026. Even if it did, a missing row would reflect NESO's forecast, not what happened, so the grade would not change.

**Why the baseline winter.** Gate 0's test, at least 95% of half-hours with exactly one row, is set on the baseline winter. It is the one complete comparison winter whose rows could be counted before the project's rules are frozen. The primary window, 6 November 2026 to 31 March 2027, is still open, and is checked to the same threshold after it closes. The two counts answer different questions: the first asks whether the comparison winter is usable, the second will ask the same of the primary winter.

What is known of the primary window so far is three missing days. Counted on 30 November 2026, SEIMPPR23 had no rows on 11, 12 and 13 November 2026. Measured against the whole 146-day window, that is 2.05% of days; if no other day were missing, coverage would be 143 of 146 days (97.9%). Measured against the 23 days from 6 to 28 November, it is 13.0%, leaving 20 of 23 days (87.0%). Neither is a result: four months of the window remain. FLOWSTH's rows for the primary window have not been counted.

**1b. Which units sit on the relief side: Bounded.** NESO maps units to constraints for its own skip-rate measures, under its methodology of 15 October 2026, but does not publish the mapping. Its unit-level file of skips behind constraints names units and months, but no constraint (field names checked 30 November 2026).

The project therefore built the mapping by hand. Each unit was placed from a written source: NESO's October 2026 network diagram, the TEC register of transmission connections, and the distribution network operators' registers of embedded capacity. The project plan (`PLAN.md` §8) lists the rules in order, and every placement that rests on a judgment is flagged.

Gate 0 tested the share of **candidate registered MW** placed on the relief side. Candidate MW is the registered capacity of units placed on the relief side plus units with no side. Units placed on the other side are left out, because they cannot be on the relief side. Capacity is the generation capacity registered in BMRS, read as reference data. The test needs at least 95%.

- **SEIMPPR23: 100.00%, or 94.41% if Enfield is counted as unassigned.** Enfield, a gas plant with 444 MW of capacity registered in BMRS, connects at Brimsdown, whose circuits run to substations on both sides of the boundary. No written source gives it a side, so it is bracketed. Every SEIMPPR23 result in Part 2 is computed with Enfield inside and outside, and holds only if it holds in both. Every other candidate unit has a side.
- **FLOWSTH: 98.19%.** It falls below 95% only if two placement rules are refused together, giving 94.38%. One places units by their grid-supply-point group; the other places transmission sites not drawn on the diagram.

The **margin** is the further unassigned capacity the test could absorb before the share fell below 95%: about 395 MW for SEIMPPR23 and 1,060 MW for FLOWSTH. Enfield's 444 MW exceeds SEIMPPR23's margin, which is why its treatment decides that group's pass.

The row is Bounded because the remaining doubt can be bracketed. Placing every unassigned unit first on the relief side, then off it, gives the two ends.

**1c. How strongly each unit relieves the limit: Unanswerable (PROVISIONAL).** Units on the same side of a boundary do not all relieve it equally. Measuring that needs network sensitivity factors by period. A search of NESO's site on 28 November 2026 found none. NESO publishes a map of named boundaries and has said it has no table translating them. The question was put to NESO on 30 November 2026; the grade stays PROVISIONAL until it replies.

**1d. Whether gas was needed for voltage, inertia or long runs: Bounded.** NESO's Constraint Breakdown dataset gives daily costs and volumes of constraint actions by category: thermal, voltage and inertia. It does not give them by action, unit or constraint. A day's totals cap what any half-hour in it can contain, so a day with no voltage or inertia actions rules those reasons out for that day. A need for a unit to keep running for long periods is not recorded at all. BMRS dynamic data, such as stable export limits and minimum non-zero times, show how inflexible a unit is, but not why NESO kept it running.

### Supply: what the other units could provide

**2a. Energy each battery could deliver: Unanswerable.** A battery's power is public; its stored energy is not. Under the GC0166 grid-code change, a battery declares the energy it can deliver (MDO) and absorb (MDB). Units adopt the change one by one, on no published schedule (`dispatch-realisation` I7a), and BMRS has published the declarations since 25 June 2026. Public data cannot verify those declarations, and NESO uses them as submitted. NESO computes each battery's state of energy for its own scheduling but does not publish it. No public register records usable MWh by unit (`dispatch-realisation`: R5a, P4a, R31).

**2b. Capacity already committed to reserve or response: Bounded.** NESO's auction results give contracted MW by auction unit, which does not map to a Balancing Mechanism unit. `dispatch-realisation` could not certify a single eligible unit-week free of contracts (R27). That is a failure to link auction units to Balancing Mechanism units (247 of 252 auction units unmatched), not evidence that any one unit held a contract. NESO knows, by unit, which units hold contracts, but does not publish it (R29). The direction of the error comes from what a contract is: participants must hold back, within their declarations, the energy their contracts need (NESO's MDO/MDB best practice guide, v3; `dispatch-realisation` M12 and R31). A contract can only reduce what a battery can give the Balancing Mechanism, so what a battery appears to offer is an upper limit on what it can.

**2c. What interconnectors could offer: Bounded.** Interconnector flows follow cross-border trading and NESO's trades with neighbouring operators, not Balancing Mechanism offers, though some interconnectors do submit offers. Counting them as zero understates supply, so the direction is known.

**2d. Who controls each unit's dispatch: Unanswerable.** BMRS records each unit's lead party. That is the proxy, with parent company from company records as a second one. The lead party is not always the owner or the optimiser who sets the offers. `dispatch-realisation` records this as a known limitation (I4), not a measured result. Grouping by lead party could split one owner's units across several lead parties, which would likely understate concentration. It could also pool several owners' units under one optimiser, which would overstate it. No source establishes which effect dominates.

**2e. What each unit offered, and which offers NESO accepted: Answerable.** BMRS publishes four records for each unit. Its bid-offer data give the prices and volumes at which it will move. Its physical notification gives the output it plans. Its maximum export limit caps its output. Its acceptances show which offers NESO took. Physical notifications, export limits and acceptances were checked in `dispatch-realisation`. Elexon's API specification, read on 2 December 2026, gives the bid-offer data's prices and levels by unit, offer pair and half-hour, and a system-action flag on each acceptance. The specification does not define that flag, which matters for row 3a's proxy, not for this row.

The grade says only that BMRS records these facts. Whether it holds a complete record for every unit and half-hour in scope is coverage. BMRS counts records without returning their values only across the whole market, not by unit, so that count waits for the scoring run, after the project's rules are frozen. If the count finds records missing, the grade stays Answerable, because it describes what BMRS records, and the coverage column reports the shortfall. The consequence of a shortfall is fixed in advance: a group with fewer than 95% of its near-limit periods complete is handled as if it had failed Gate 0 (`PLAN.md` §8).

### Requirement: how much relief NESO needed

**3a. How much relief each constraint needed: Unanswerable.** No record ties an accepted action to the constraint it served, and no actual flows are published. NESO's daily thermal constraint costs (row 1a) tie cost, not energy, to a constraint group, and a day's cost cannot be turned into megawatt-hours without the prices of the actions behind it. The proxy is the energy NESO accepted on the relief side in actions it flagged as system actions. It is partly the result of the very dispatch under study, and system actions have other causes, so its direction of error is not established. Some effects push it below the need. Relief NESO obtains outside the Balancing Mechanism, through trades with neighbouring system operators or by switching the network, is not counted, and NESO may turn to those routes when offers inside the boundary are expensive. Other effects push it above the need: actions flagged as system actions for voltage, inertia or other reasons are counted. No source establishes which dominates.

**3b. Why a battery was skipped: Unanswerable.** NESO's skip datasets record the stage at which each skip occurred, not its reason (`dispatch-realisation` `DATA_SOURCES.md`).

### Cost, structure and conduct

**4a. Each gas unit's marginal and opportunity cost: Unanswerable at unit level.** No public source gives heat rates, start costs or minimum-run costs by unit. A web search on 2 December 2026 found only generic benchmarks, such as the government's electricity generation costs reports. The data are held by owners. Ofgem can request them from generation licensees (standard licence condition 13), from market participants under REMIT, and under its concurrent Competition Act powers.

**4b. Structure: whether one portfolio was pivotal: Unanswerable.** The structural question rests on rows 1a, 1c, 2d and 3a, all unanswerable, so it cannot be established either. Part 2 of this project measures a proxy for it. That proxy is the share of half-hours in which one gas portfolio was pivotal, with batteries counted three ways. What the proxy can and cannot show is set out in section 7.

Pivotal here is a quantity test, the residual supply index used by market monitors. A portfolio is pivotal when everyone else's offered energy, at any price, falls short of the need. The test uses no prices or costs, so it needs neither row 4a nor any judgment of what a price should be. An offer counts however high its price: a battery offering at £5,000/MWh is still counted as able to cover the need. Counting every offer makes the test less likely to find any portfolio pivotal. That asymmetry belongs to this choice alone. Other choices push the other way: the count with no batteries makes pivotality more likely. Others push in no known direction (rows 1a, 1c and 3a). So no Part 2 result, positive or negative, is robust to every choice; each is reported with the conditions it rests on. It is narrower than market power in general. A portfolio can set high prices without being pivotal, when rivals offer enough energy but only at much higher prices. Measuring that needs offer prices and, to tell a high price from a high cost, row 4a. Part 2 does not measure it.

**4c. Conduct: whether a portfolio's owner used that position: Unanswerable.** Conduct needs row 4a and evidence of intent, which public data do not hold. As context, no constraint-specific licence condition covers offers on the import side, where SEIMPPR23 sits (Ofgem's TCLC guidance of 10 June 2024 and IOLC decision of 31 August 2023). In May 2025 Ofgem confirmed that the TCLC does not reach offer prices, and chose not to consult on extending it to offers or to import-side constraints at that stage. That is a reading of Ofgem's published guidance, not a finding and not legal advice. This note does not assess any generator's conduct under the Competition Act 1998, which applies whatever the licence conditions say.

## 6. What would close the gaps

**Most gaps would close with data NESO already holds.** Each disclosure below names the row it would raise.

| Holder | Disclosure | Rows raised |
|---|---|---|
| NESO | Actual half-hourly flows and limits by constraint | 1a, 3a in part |
| NESO | Whether its SEIMP cost group covers the SEIMPPR23 boundary | 1a, for SEIMPPR23 |
| NESO | Its unit-to-constraint mapping, with sensitivity factors | 1b, 1c |
| NESO | A category (thermal, voltage, inertia) on each accepted action | 1d |
| NESO | The constraint each accepted action served | 3a |
| NESO | A reason for each skip | 3b |
| NESO | Reserve and response auction results keyed to Balancing Mechanism units | 2b |
| NESO | Each battery's state of energy, which it already computes for scheduling, or its checks of declared energy against metered delivery | 2a |
| Battery operators, through public registers | Usable MWh in the existing energy field, keyed to Balancing Mechanism units | 2a in part |
| Owners and optimisers, through a public register | The optimiser or controlling party for each Balancing Mechanism unit | 2d |
| Owners, to Ofgem | Unit heat rates, start costs and minimum-run costs | 4a, and with the rows above, 4b and 4c |

Rows 2c and 2e need no disclosure. Interconnector supply is structural and is handled by a sensitivity. Row 2e's open question is coverage, which the scoring run counts.

## 7. What this note does not say, and what follows

**This note grades data. It makes no finding about any company, plant or unit, and none should be read into it.**

An unanswerable row does not mean that anyone has market power. It means that public data cannot settle the question either way. The note is silent on conduct: on whether any company priced high, and why.

**What Part 2's proxy can show (row 4b).** Part 2 of the project takes one gap, the energy batteries could deliver (row 2a), and measures how far it moves the structural proxy. It counts batteries three ways, none verified, and reports how often one gas portfolio was pivotal under each.

- It can show how often, in half-hours the day-ahead forecast put near the limit and in which NESO accepted relief-side offers, the other portfolios' offered energy fell short of the energy NESO accepted.
- It can show how much that share depends on how batteries are counted. The middle count uses batteries' declared energy, which NESO's own trial found overstated (PROVISIONAL: the trial is cited in `dispatch-realisation` but not yet in its ledger). If published declarations err the same way, that count overstates battery supply and understates pivotality.
- It treats every MWh offered on the relief side as equally effective, because sensitivity factors are not public (row 1c). Units at different points in the network relieve a boundary by different amounts, and no source establishes which way this biases the share.
- It cannot show that the constraint bound, that NESO needed any one portfolio's units, that any price was high, or that any owner used its position.

Part 1 can say that a gap exists. Only Part 2 can say how much one gap matters. Part 2's rules are fixed and published before any data from its scoring window, winter 2026–27, are read. It is scored once, after that window closes on 31 March 2027.

Two things follow this note:

- **Worked examples,** published as an addendum. They apply the project's event audit to winter 2024–25, a window Part 2 never uses, and turn several rows of the matrix into counts over real half-hours.
- **A coverage check of BMRS records** at the scoring run: offers, acceptances, physical notifications and export limits for every assigned unit. That check settles row 2e's coverage.

## Sources

| Source | Read | What was read |
|---|---|---|
| NESO, Day Ahead Constraint Flows and Limits | 28 and 30 Nov 2026 | Group codes, date ranges, rows per half-hour (baseline) and per day (SEIMPPR23). No flow or limit |
| NESO, England and Wales network diagram, October 2026 | 28 and 30 Nov 2026 | Boundaries, flow arrows, substation positions |
| NESO, constraint-level skip-rate methodology v1.0 (15 Oct 2026) | 28 Nov 2026 | That NESO maps units to constraints |
| NESO, Skips Behind Constraints files (17 Sept 2026) | 30 Nov 2026 | Field names |
| NESO, Constraint Breakdown | 28 Nov 2026 | Dataset description and categories |
| NESO, GSP–Gnode lookup (2018) | 30 Nov 2026 | Grid supply point groups |
| NESO, TEC register | 30 Nov 2026 | Sites, plant types, status, registered MW |
| UK Power Networks, SSEN and NGED Embedded Capacity Registers; UKPN and SEPD LTDS | 30 Nov 2026 | Grid supply points and substations |
| BMRS reference data | 30 Nov 2026 | Units, lead parties, registered generation capacity |
| Ofgem, TCLC guidance (10 June 2024) and IOLC decision (31 Aug 2023) | 28 Nov 2026; TCLC date 2 Dec 2026 | Scope of each condition |
| `dispatch-realisation` `ASSUMPTIONS.md` (R5a, P4a, R27, R29, R31, I4) and `DATA_SOURCES.md` | 2 Dec 2026 | Findings cited, not re-derived |
| Elexon, Insights API specification | 2 Dec 2026 | BOD and BOALF fields; the market-wide data-status count |
| NESO Data Portal, seven searches | 2 Dec 2026 | Dataset titles; no actual-flow dataset found |
| NESO, Thermal Constraint Costs | 2 Dec 2026 | Field names, constraint groups, date ranges. No cost values |
| Ofgem, Update on the TCLC call for input (16 May 2025) | 2 Dec 2026 | Scope of the TCLC; options not consulted on |
| DESNZ, electricity generation costs reports (2023, 2025) | 2 Dec 2026 | That only generic gas costs are published (row 4a) |
