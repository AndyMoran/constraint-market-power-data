# Writing Standard

Applies to every document in this repository: READMEs, plans, ADRs, ledgers, code comments, commit messages and papers.

Based on Strunk and White, *The Elements of Style*, and William Zinsser, *On Writing Well*. The rules below are paraphrased and adapted for technical writing.

**The standard:** a capable reader who wasn't in the room understands it on the first read.

## Rules

1. **Lead with the point.** The first sentence of a section states the decision or finding. Reasons follow.
2. **Omit needless words.** Cut "in order to", "it should be noted that", "basically", "very", "actually". If a sentence survives losing a word, lose it.
3. **One idea per sentence.** Split sentences over ~30 words. A sentence with two parentheses or a dash and a semicolon is two sentences.
4. **Active voice, named actor.** "NESO publishes MDO", not "MDO is published". Use the passive only when the actor is unknown or doesn't matter.
5. **Positive form.** Say what is: "late", not "not on time". Keep negatives for real prohibitions: "Never re-derive a published number to verify it."
6. **Specific and concrete.** Numbers with units, dates, names, sources. "MDO + MDB within 5% of usable MWh in 80% of settlement periods" beats "declarations are mostly consistent". (Illustrative, not a result.)
7. **Hedge once, precisely.** Put uncertainty in a range or a ledger status, not in stacked qualifiers ("may possibly", "somewhat likely").
8. **Keep related words together.** Put the qualifier next to what it qualifies. Use parallel structure in lists.
9. **One term, one meaning.** Define a term once and use it the same way every time. Don't vary words for elegance.
10. **State each rule once.** Link to it elsewhere instead of restating it. Copies drift.
11. **Current state in the document; history in the log.** Retired decisions move to the decision log or an ADR. Ledgers are the exception: strike through, never delete.
12. **Write for one reader.** Name them at the top of each document, e.g. "for a reviewer checking the method".
13. **Plain words.** Use jargon only when the reader needs it, and define it on first use.
14. **Rewrite.** A first draft is for the writer. Revise before committing.

These rules serve clarity. Break one only when following it would make the meaning less clear.

## Rules for this project

These come from the sister project, `dispatch-realisation`, and from this plan's own reviews.

15. **Words never used of a portfolio, company or unit:** monopoly, abuse, abusive, exploited, manipulated, gamed, exercised market power, compliant, non-compliant. Version 1 measures a structural condition and grades data; it makes no finding about conduct (`PLAN.md` §1). Quote such a word only when reporting someone else's claim, with its source.
16. **Defined terms keep their definitions.** "Pivotal", "near-limit period", "relief-side actions", "offered energy", "common base" and the matrix grades (answerable, bounded, unanswerable) mean only what `PLAN.md` defines. Don't write "binding" for "near-limit", or "available" for "offered".
17. **Say what a number is conditional on.** A pivotal share is conditional on the near-limit forecast, the proxy R and the side assignment. Say so beside the number, once, or link to where it is said.
18. **Label anything unchecked PROVISIONAL**, and name the check that would settle it.
19. **Correspondence:** never quote or cite an email until the sender permits it. Cite it as "email to the author from [organisation], [date], published with permission given on [date]". Take the date from the email's header, not from its text.
20. **Feedback is checked, not adopted.** Each review point is tested against the plan and its sources. The decision log records which points were taken, which were not, and why.

## Checklist before commit

- [ ] Does each section's first sentence state its point?
- [ ] Any sentence over 30 words? Split it or justify it.
- [ ] Any parenthesis over ~10 words? Make it a sentence or a link.
- [ ] Any claim without a number, a source or a ledger ID?
- [ ] Any rule stated in two places?
- [ ] Any retired content still in the live text?
- [ ] Any word from rule 15 used of a portfolio, company or unit?
- [ ] Any unchecked claim not marked PROVISIONAL?
- [ ] Read it aloud. Rewrite wherever you stumble.

## Example

From an early draft of the README of `dispatch-realisation`, this project's sister.

**Before (one sentence, 48 words):**
> The £ estimate comes from within-unit change over time (each unit's GC0166 switch date, the end of NESO's grace period, changes in redeclaration behaviour), using whichever pre-registered design the adoption data supports (staggered event study if switch dates are dispersed; otherwise within-unit fixed effects or a grace-period dose-response).

**After (two sentences, 51 words):**
> The £ estimate comes from change within each unit over time: its GC0166 switch date, the end of NESO's grace period, or shifts in its redeclaration behaviour. Which design is used depends on how spread out the switch dates are, and the rule for choosing was fixed in advance (PROJECT.md §5A).

The rewrite splits two ideas into two sentences and replaces a nested parenthesis with a colon list. It also points to where the design rule lives instead of restating it. It is not shorter, and doesn't need to be: clarity, not word count, is the test.
