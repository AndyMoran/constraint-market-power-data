# What Public Data Can and Cannot Show About Gas Market Power Behind GB Constraints

For: anyone deciding whether to rely on, review or reuse this project.

**Status, 5 December 2026.** The plan (`PLAN.md`, v2.1.25) is frozen at tag `v1.0-freeze`, DOI [10.5281/zenodo.24870598](https://doi.org/10.5281/zenodo.24870598). It was registered earlier at tag `v1.0-registered`, DOI [10.5281/zenodo.24844853](https://doi.org/10.5281/zenodo.24844853). Gate 0 passed, Part 1 is published (`PART1.md`), and the event audit's method was worked out on winter 2024–25, a window Part 2 never uses (`WORKED_EXAMPLES.md`). Its predictions for the scored winter are in `predictions/`. The pivotality pipeline passed its known-answer tests (Gate 1): on 12 synthetic groups, 100 runs each, it recovered every planted answer (`python -m cmpd.known_answer`). The window loader was checked, records only, on winter 2024–25 (`python -m cmpd.window_check`). No flow, limit, offer or gas unit value from any window Part 2 scores has been read. By a logged deviation (D1, `PLAN.md` §14), the baseline winter 2025–26 is scored now with `python -m cmpd.scoring --window baseline`; the scoring code was committed before any of its values were read. A second deviation (D2), made after that first look, bounds short holes in Elexon's published MEL data instead of counting the half-hour as incomplete; coverage is reported both ways. The scored winter closes on 31 March 2027; the code refuses its data until 1 April 2027, and the one scoring run follows.

---

## In plain terms

GB's transmission network has bottlenecks. When too much power needs to flow across one, the system operator, NESO, pays power stations on the far side to run harder. If only one company there can supply what is needed, it can name its price. People sometimes say gas plants behind constraints hold that kind of power.

To check the claim, you would need four things:

1. **Which plants can relieve the bottleneck.**
2. **How much the others could really have supplied,** batteries included.
3. **How much relief was needed.**
4. **What each plant's energy cost to produce.**

Public data supply some of these, bound others, and miss some entirely. This project says which, and then measures how much one gap changes the answer.

It makes no finding about any company. It reports what can be shown from public data, and what cannot.

## The two parts

- **Part 1, the answerability note.** Lists the four prerequisites as fourteen questions and grades each as answerable, bounded or unanswerable from public data. For each gap, it names who holds the missing data and what disclosure would close it. It reads no outcome data, and is published before the plan is frozen (`PART1.md`; its rules are in `PLAN.md` §3).
- **Part 2, the pivotality study.** For one import constraint around London and the South East, it measures how often one gas portfolio's offered energy was needed to cover NESO's relief actions in half-hours forecast to be near the limit. It counts batteries three ways, because public data cannot verify their declared energy, and reports how far the answer moves between the three. A north–south boundary serves as a negative control. An event audit then takes each half-hour in which a gas peaker was used while a battery on the same side offered and was not, and records which explanations public data can rule out (`PLAN.md` §§4–9).

Every Part 2 result is conditional on a day-ahead forecast of flows, a proxy for the relief needed, and a hand-built mapping of units to each side of the boundary. Those conditions are stated beside each result.

## What it does not claim

It does not study prices, markups or costs. It does not say why NESO skipped a battery. It does not rank sites, name portfolios, or find that any company has, or has used, market power. Results are published by constraint group and view only, under the disclosure rules in `PLAN.md` §10.

## Repository

| Path | What it holds |
|---|---|
| `PLAN.md` | The question, definitions, gates, confounders and decision log |
| `LITERATURE.md` | Prior work, and what this plan borrows from it |
| `WRITING.md`, `PIPELINE_RULES.md`, `CODING.md` | How documents and code are written |
| `config/preregistration.yaml` | Definitions, fixed at Gate 0 and frozen before any outcome data are pulled |
| `src/cmpd/access.py` | The only way the code reads source data, from NESO's data portal and Elexon's BMRS. Before the freeze it refuses any value column; until 1 April 2027 it refuses the confirmatory window's days, frozen or not |
| `src/cmpd/probe.py` | Metadata only: each constraint group's time range and row count, its rows per day, a file's field names, or a dataset's file list |
| `src/cmpd/definitions.py` | Reads and checks Part 2's definitions (`PLAN.md` §5.1–5.6) from the config |
| `src/cmpd/pull.py` | Saves the event audit's method-window data (`PLAN.md` §5.7 step 7) to `data/raw/method_window/`; runs only while that window is open |
| `src/cmpd/event_audit.py` | The event audit (`PLAN.md` §5.7) on saved data: acceptance prices for candidate half-hours, then events, tests E1–E4 and counts, written to `data/interim/event_audit/` |
| `tests/` | Tests for both |

Raw and interim data are never committed.

## Running it

Needs Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run ruff format --check .
uv run ruff check .
uv run mypy
uv run pytest
uv run python -m cmpd.probe groups
uv run python -m cmpd.probe days <group> <first-day> <last-day>
uv run python -m cmpd.probe fields <resource-id>
uv run python -m cmpd.probe files <dataset-id>
uv run python -m cmpd.probe skip-constraints
uv run python -m cmpd.probe bmrs-coverage <BOD|BOALF|PN> <first-day> <last-day>
uv run python -m cmpd.probe bmrs-units [<bm-unit> ...]
uv run python -m cmpd.pull method-window
uv run python -m cmpd.event_audit prices
uv run python -m cmpd.event_audit run
```

The probe needs network access to NESO's data portal and Elexon's BMRS. It prints only codes, times, counts, field names, file names and dates, and BMRS reference data (lead parties, fuel types, registered capacity).

The pull reads values, so it runs only while the config's method window is enabled, and only for days inside it. It saves each request as JSON Lines with a `.meta.json` beside it, and a rerun resumes where it stopped.

## Sister project

[`dispatch-realisation`](https://github.com/AndyMoran/dispatch-realisation) asked whether GB battery declarations can be audited from public data. Its answer, "partly", is why this project counts batteries three ways. References such as R29 or M13 point to that project's `ASSUMPTIONS.md`.

## Data

All sources are public: NESO's data portal, under the NESO Open Licence, and Elexon's BMRS, under the BMRS open data licence. `DATA_SOURCES.md` lists each source, its licence and attribution, what every saved file records, and how to check the baseline winter's results from its pinned inputs. The baseline's raw files (6.8 GB, 4,432 files) are archived on Zenodo, DOI [10.5281/zenodo.24945654](https://doi.org/10.5281/zenodo.24945654), to go with the tag `v1.0-baseline`. `RUNBOOK.md` gives the scoring run's commands, from 1 April 2027.

## AI use

This project was developed with help from AI tools: Claude, ChatGPT, Microsoft Copilot, DeepSeek, Kimi and Z.ai. They were used for drafting, code, review and checking sources. The work is designed so that results are calculated numerically and checked against ground truths, through known-answer tests on synthetic constraint groups, and so that assumptions are checked against original sources. The author is responsible for every decision and result.

## Licence and citation

Code and documents: MIT (`LICENSE`). The plan is registered at tag `v1.0-registered`: DOI [10.5281/zenodo.24844853](https://doi.org/10.5281/zenodo.24844853). The plan is frozen at tag `v1.0-freeze`: DOI [10.5281/zenodo.24870598](https://doi.org/10.5281/zenodo.24870598), a new version of the same Zenodo record. The baseline winter's raw inputs: Moran, A. (2026). *Baseline winter 2025-26: Data* [Dataset]. Zenodo. DOI [10.5281/zenodo.24945654](https://doi.org/10.5281/zenodo.24945654).

Andy Moran (Heaviside Analytics) · ORCID [0009-0004-2194-8084](https://orcid.org/0009-0004-2194-8084)
