# Two exploratory checks for the scoring run (registered before 1 April 2027)

Registered 17 December 2026, before any value in the confirmatory window was read. Neither check is part of the frozen confirmatory test (PLAN §8 item 7). Both are exploratory description: every figure they give is labelled exploratory wherever it appears. Neither changes a confirmatory result, and neither may be changed because of a result. A change to either definition before 1 April 2027 is a logged row in PLAN §14; after that date, none.

Window: confirmatory, 6 November 2026 to 31 March 2027. Group: SEIMPPR23, main run, Enfield inside and outside. FLOWSTH is reported beside it as context, with no claim. Both run after the confirmatory scoring and event audit are archived (`RUNBOOK.md` §6).

Why: the 2024–25 event audit found idle battery offers far smaller than the gas steps NESO accepted: a median of 3 MWh against 149 MWh, across 154 events (chart 1). That is a size comparison, not NESO's reason. X1 asks whether batteries' limited energy matters over consecutive half-hours; X2 describes where battery headroom sat.

## X1. Gas as a group across consecutive half-hours, with battery energy limited

**Question.** In how many scored half-hours was gas, taken as a whole, needed to cover the relief NESO accepted, once each battery's offers are limited by the energy it declared (MDO) across consecutive half-hours, rather than counted afresh in each one?

The baseline's all-gas count (PLAN §10, first exception, count (a)) lets a battery offer the same energy in every half-hour. On a long near-limit spell, a battery cannot deliver its declared energy more than once.

**Definition.**

- The scored half-hours, R, the relief side and the unit classes are those of the frozen scoring (PLAN §5.1–5.4) and of count (a), by unit: gas units are units with registered gas capacity.
- A **block** is a run of consecutive scored half-hours on one settlement day. A half-hour that is not scored ends a block.
- Within a block, an adopted battery's usable energy in half-hour *t* is the smaller of its V1 offer in *t* and its MDO at gate closure for *t* minus the energy counted for it in the block's earlier half-hours (never below zero). The battery is counted as giving all its usable energy in each half-hour, in time order.
- "MDO at gate closure for *t*" is §5.3's: the latest record published at or before gate closure that covers the start of *t*. A redeclaration after gate closure is not used.
- This is an accounting rule, not a bound. Gate closure for *t* falls before the block's previous half-hour starts, so MDO for *t* cannot already reflect energy the battery gave in it, and subtracting that energy is consistent. But a battery that recharged within the block, or that could have saved energy for a later half-hour, would have more to give than the rule counts; spending in time order can also leave later half-hours short. So X1's count can sit above or below what an ideal schedule would give, and it is reported as an accounting result, not as a lower or upper bound on the half-hours in which gas was needed.
- A battery before its adoption date (§5.6) has no declared energy, so no budget across half-hours can be built for it. It counts at its V1 energy in each half-hour, as in count (a), and the number of such battery-half-hours is reported beside the result.
- An adopted battery with no MDO at gate closure for *t* is bounded as under deviation D3: counted at zero and at its full V1 offer. A half-hour's answer stands only if both bounds give the same answer; otherwise it is open.
- Gas is **needed** in a half-hour when the non-gas units' usable offered energy is below `pivotal_below` × R (PLAN §5.5).

**Output.** The count of half-hours in which gas was needed under X1, beside the unchanged V1 count (a) for the same run; the number open; the number of blocks and their lengths; the battery-half-hours before adoption.

**Public.** Aggregate counts only, by group, run and Enfield setting, under PLAN §10's first exception. Nothing by half-hour, day or portfolio.

**Not asked.** Why NESO accepted gas; inertia or any other service; anything about gas being "favoured".

## X2. Where each battery's headroom went

**Question.** In the scored half-hours, how was each relief-side battery's upward room split between output already in its own physical notification (PN), headroom it offered NESO and headroom it did not offer, set beside the energy it declared (MDO)?

**Definition.** For each battery and scored half-hour, in MWh over the half-hour, with MEL and PN interpolated as in PLAN §5.3:

- headroom *H* = integral of max(0, MEL − PN);
- offered *O* = offer headroom as in §5.3, the integral of max(0, min(sum of offer-pair levels, MEL − PN)), so *O* ≤ *H*;
- planned *P* = integral of max(0, PN): output the battery's own plan already had it delivering;
- not offered *U* = *H* − *O*;
- declared *E* = MDO at gate closure for the half-hour, blank for a battery before adoption or with none.

A half-hour in which the battery's PN or MEL is missing is left out and counted.

A charging battery (PN below zero) has headroom above MEL × 0.5 h, because stopping its charge is upward room too. So *O* / *H* is the offered share of the whole upward swing, stopping charging included, not only of export above zero. The write-up says so.

**Output, pooled over the scored half-hours.** Totals of *P*, *O*, *U* and *E*; the offered share of headroom, *O* / *H*; the number of battery-half-hours in which *O* < *H* while *E* ≥ *H* (offered less than its headroom although it declared enough energy for all of it); and the number in which *E* < *H* (declared energy below headroom). MDO is the energy a battery declares it can deliver in the Balancing Mechanism; energy it holds for other services, such as frequency response, may sit outside it. So *E* < *H* means declared energy below headroom, not an empty battery, and is never worded as one. Each for adopted batteries, batteries before adoption, and all together.

**Public.** Pooled figures across all relief-side batteries only, and only where at least three battery lead parties contribute (the event audit's floor, PLAN §10). Rows by unit or lead party stay internal.

## Wording, for any write-up

Use "offered share of headroom", "planned output" and "not offered". Never "withheld", "held back", "chose", "to chase returns" or any other term `WRITING.md` rule 15 rules out. A battery that offers little may be managing its state of charge, meeting other contracts, or pricing to its costs; the data cannot tell these apart.
