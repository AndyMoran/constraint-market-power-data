# Pipeline Rules

How the code in `src/` is built. Each rule is a lesson learned the hard way, on an earlier project or on `dispatch-realisation`, restated for this pipeline.

For: anyone writing or reviewing code in this repository.

`CODING.md` says how each function is written. Definitions come from `PLAN.md` and, once frozen, `config/preregistration.yaml`; code implements them and never restates them in a different form.

---

## 1. Enforce checks in the pipeline, not in the reading

Any check that matters is a check in `src/` that stops the run: units, value ranges, row counts, sign conventions, and the share of registered MW assigned to a side (Gate 0). A chart that looks wrong is a prompt to investigate, not a check.

## 2. Fail visibly; define the failure before the success

Before writing a step's happy path, decide what it outputs when it fails. API errors, missing half-hours and unparseable files produce explicit records with a reason. Nothing is dropped silently. Every run writes a coverage report: what was requested, what arrived, what was excluded and why.

## 3. Excluded is not deleted

A near-limit period that cannot be scored stays in the count table with its reason: R below 1 MWh, a shortfall period, incomplete records. It never counts in a denominator. A unit that cannot be assigned to a side is listed, not dropped. Readers can see what is missing and why.

## 4. Make invalid states unrepresentable

Each record carries exactly the fields its stage has produced:

`raw → validated → assigned → scored`, or `excluded(reason)` at any point.

Enforce this with schemas (pydantic or pandera). A period marked "scored" without an R value fails validation rather than reaching a table.

## 5. Each stage writes a complete output

Every stage's output is a valid end state, not a half-finished one. A rerun resumes from the last complete stage rather than starting over.

## 6. Version every stored format from first use

Output tables, manifests and intermediate files carry an explicit schema version from the first release, with a stub migration path. Keep the version identifiers separate:

| Identifier | Versions |
|---|---|
| Git tag | Code |
| Manifest | Data vintage |
| Schema version | Output table format |
| Zenodo deposit | Pre-registration |

A change to one does not imply a change to the others.

## 7. Never re-derive a number to verify it

Upstream data revise: settlement runs, BOD, NESO reissues. A fresh pull can legitimately produce a different number. Verify a published figure against its pinned run (manifest + code tag + output hash), not against a new download. A fresh pull is a new version and is reported as one.

## 8. Deterministic by construction

Sort inputs, fix random seeds, pin library versions, and set bins and windows explicitly. The same inputs and code must give byte-identical outputs. CI tests this.

## 9. Check the property, not the label

Identify things from the data and from written sources, not from names or announcements:
- A battery's adoption date is its first non-default MDO or MDB submission, not a scheduled date.
- A peaker is identified by the Gate 0 tagging rule, not by a unit's name.
- A parent company is identified from ownership evidence, not assumed from the lead party's name.
- A sign convention comes from a written source (NESO's diagram arrows, the BSC), never from what the data look like.

## 10. Declare degraded modes in the output

When a planned input is missing (NESO's unit-to-constraint mapping unpublished, MDO absent for a battery, interconnector offers absent), the output records which mode it ran in, as a field, not a footnote. Leave a component out rather than filling it with a placeholder.

## 11. State what each number shows and doesn't show

Keep a claims map: for each published output, what it supports and what it doesn't. Example: a pivotal share shows how often one gas portfolio's offered energy was needed to cover relief-side actions in near-limit periods. It doesn't show prices, intent, or that any company exercised market power.

## 12. Hard limits fail the build; everything else is monitored

CI fails on schema violations, non-determinism and missed known-answer bands (`PLAN.md` §7). It tracks run time and data volume without failing on them.

## 13. Derive, don't maintain in parallel

Field tables in the documentation are generated from the schema code. The published table's format is derived from the internal one. Two hand-maintained copies of a structure drift apart.

## 14. Retiring something means sweeping every reference

A retirement is done when the decision log has an entry *and* a search of all code and documents for the retired term comes back clean.

## 15. Deferred is not cut

Every out-of-scope item is labelled either **deferred** (with what would bring it back) or **cut** (with the reason).

## 16. Decide before looking, in code

Before the freeze, the pipeline can read only counts, date ranges and metadata: never a flow, limit, offer, PN or gas unit value. The rule is enforced by the code that reads data (`CODING.md` §5), not by good intentions. Gate 0 and Part 1 run under it. The guard lifts only when the freeze tag exists, with one exception: value reads inside the method-development window, once it is opened by a logged decision (`PLAN.md` §5.7). That window may not overlap any plan window, and the code refuses to start if it does. The freeze does not open the confirmatory window early: its days stay refused until the day after it closes, so the one scoring run is the first look at them (`PLAN.md` §8).

## 17. Join on what was known at the time

A record enters a half-hour only if it was published by the time that half-hour's decision was made: BOD at gate closure, MDO at or before gate closure, the constraint forecast at day-ahead. Join on publish time, never on the period a record covers. A join on the covered period lets later revisions leak into earlier decisions.

## 18. Disclosure rules are code, not editing

The thresholds in `PLAN.md` §10 (three gas portfolios, three peaker portfolios, k + 2 for joint results) are applied by the code that writes public outputs, with complementary suppression: a cell is also withheld if it could be recovered from a total or another cell. In doubt, withhold. No public output carries a lead party, parent company or BM unit ID.
